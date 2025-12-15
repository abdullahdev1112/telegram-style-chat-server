#
# This file is licensed under the Affero General Public License (AGPL) version 3.
#
# Copyright (C) 2024 New Vector, Ltd
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#

"""
Handler for WhatsApp-like story/status functionality.

Stories are ephemeral 24-hour posts stored in Redis with automatic expiry.
Media files are stored in the standard media repository.
"""

import logging
import json
import uuid
from typing import TYPE_CHECKING, Dict, List, Optional

from synapse.api.errors import Codes, NotFoundError, SynapseError
from synapse.metrics.background_process_metrics import wrap_as_background_process
from synapse.types import JsonDict

if TYPE_CHECKING:
    from synapse.server import HomeServer

logger = logging.getLogger(__name__)

# Story expiry time: 24 hours in milliseconds
STORY_EXPIRY_MS = 24 * 60 * 60 * 1000


class StoryHandler:
    """Handler for story/status operations."""

    def __init__(self, hs: "HomeServer"):
        self.server_name = hs.hostname
        self._clock = hs.get_clock()
        self._store = hs.get_datastores().main
        self._auth = hs.get_auth()
        
        # Redis connection for story metadata
        if hs.config.redis.redis_enabled:
            self._redis = hs.get_outbound_redis_connection()
        else:
            raise SynapseError(
                500,
                "Redis must be enabled for story functionality",
                Codes.UNKNOWN,
            )
        
        # Media repository for story files
        self._media_repo = hs.get_media_repository()
        
        # Start background cleanup job (runs every hour)
        if hs.config.worker.run_background_tasks:
            logger.info("Starting story cleanup background job")
            self._clock.looping_call(
                self._cleanup_expired_story_media,
                3600000  # 1 hour in milliseconds
            )

    async def upload_story(
        self,
        user_id: str,
        media_url: str,
        text_overlay: Optional[str] = None,
        visibility: str = "followers",
    ) -> JsonDict:
        """
        Upload a new story.

        Args:
            user_id: The user posting the story
            media_url: MXC URL of the uploaded media (e.g. mxc://server/media_id)
            text_overlay: Optional text to display over the media
            visibility: Story visibility ('followers', 'public', or 'private')

        Returns:
            Dictionary containing story_id, created_at, and expires_at
        """
        logger.info(f"User {user_id} uploading story with media {media_url}")
        
        # Generate unique story ID
        story_id = str(uuid.uuid4())
        
        # Calculate timestamps
        created_at = self._clock.time_msec()
        expires_at = created_at + STORY_EXPIRY_MS
        
        # Create story metadata
        story_data = {
            "story_id": story_id,
            "user_id": user_id,
            "media_url": media_url,
            "text_overlay": text_overlay,
            "created_at": created_at,
            "expires_at": expires_at,
            "visibility": visibility,
        }
        
        # DUAL-WRITE: Save to PostgreSQL (permanent storage)
        await self._store.create_story(
            story_id=story_id,
            user_id=user_id,
            media_url=media_url,
            text_overlay=text_overlay,
            visibility=visibility,
            created_at=created_at,
            expires_at=expires_at,
        )
        logger.info(f"Story {story_id} saved to PostgreSQL")
        
        # Store in Redis with TTL (fast cache)
        redis_key = f"story:{self.server_name}:{user_id}:{story_id}"
        await self._redis.setex(
            redis_key,
            STORY_EXPIRY_MS // 1000,  # Convert milliseconds to seconds
            json.dumps(story_data),
        )
        
        # Add to user's story index (sorted set by timestamp)
        index_key = f"story:index:{self.server_name}:{user_id}"
        await self._redis.zadd(index_key, created_at, story_id)
        await self._redis.expire(index_key, STORY_EXPIRY_MS // 1000)  # Convert to seconds
        
        # Add to cleanup index for background job
        await self._add_to_cleanup_index(story_id, expires_at)
        
        logger.info(
            f"Story {story_id} created for {user_id}, expires at {expires_at}"
        )
        
        return {
            "story_id": story_id,
            "created_at": created_at,
            "expires_at": expires_at,
        }

    async def get_stories_list(
        self,
        requester_id: str,
        limit: int = 20,
    ) -> List[JsonDict]:
        """
        Get stories from users you share rooms with (your "friends").
        
        Args:
            requester_id: User requesting stories
            limit: Maximum number of stories to return
            
        Returns:
            List of story objects with view information
        """
        logger.info(f"User {requester_id} fetching friend stories (limit={limit})")
        
        # Get all rooms the requester is in
        room_ids = await self._store.get_rooms_for_user(requester_id)
        
        # Get all unique users from those rooms (your "friends")
        friend_ids = set()
        for room_id in room_ids:
            members = await self._store.get_users_in_room(room_id)
            friend_ids.update(members)
        
        # Remove yourself from the list
        friend_ids.discard(requester_id)
        
        logger.info(f"Found {len(friend_ids)} friends for {requester_id}")
        
        # Get all story keys from Redis
        pattern = f"story:{self.server_name}:*"
        all_keys = await self._redis.keys(pattern)
        
        stories = []
        for key in all_keys:
            # Skip if this is a view key or index key
            if ":views:" in key or ":index:" in key or ":cleanup_index:" in key:
                continue
            
            story_json = await self._redis.get(key)
            if not story_json:
                continue
            
            try:
                story_data = json.loads(story_json)
                story_user_id = story_data.get("user_id")
                
                # Only include stories from friends (users in shared rooms)
                if story_user_id not in friend_ids:
                    continue
                
                # WHATSAPP BEHAVIOR: Filter expired stories (like WhatsApp)
                current_time = self._clock.time_msec()
                if story_data.get("expires_at", 0) <= current_time:
                    logger.debug(f"Skipping expired story {story_data.get('story_id')}")
                    continue
                
                # Add view metadata
                story_data["view_count"] = await self._get_view_count(story_data["story_id"])
                story_data["viewed_by_requester"] = await self._has_viewed(
                    story_data["story_id"],
                    requester_id
                )
                
                # Add like metadata
                story_data["like_count"] = await self._get_like_count(story_data["story_id"])
                story_data["liked_by_requester"] = await self._has_liked(
                    story_data["story_id"],
                    requester_id
                )
                
                stories.append(story_data)
                
            except (json.JSONDecodeError, KeyError) as e:
                logger.warning(f"Failed to parse story from {key}: {e}")
                continue
        
        # Sort by creation time (newest first)
        stories.sort(key=lambda x: x.get("created_at", 0), reverse=True)
        
        # Apply limit
        stories = stories[:limit]
        
        logger.info(f"Returning {len(stories)} friend stories to {requester_id}")
        
        return stories[:limit]

    async def get_user_stories(
        self,
        user_id: str,
        requester_id: str,
    ) -> List[JsonDict]:
        """
        Get all stories for a specific user.

        Args:
            user_id: User whose stories to fetch
            requester_id: User requesting the stories

        Returns:
            List of story dictionaries
        """
        logger.info(f"Fetching stories for user {user_id}")
        
        # Get user's story index
        index_key = f"story:index:{self.server_name}:{user_id}"
        story_ids = await self._redis.zrange(index_key, 0, -1)
        
        stories = []
        for story_id_bytes in story_ids:
            story_id = story_id_bytes.decode("utf-8") if isinstance(story_id_bytes, bytes) else story_id_bytes
            
            # Get story metadata
            redis_key = f"story:{self.server_name}:{user_id}:{story_id}"
            story_json = await self._redis.get(redis_key)
            
            if story_json:
                story_data = json.loads(story_json)
                
                # Add view info
                story_data["view_count"] = await self._get_view_count(story_id)
                story_data["viewed_by_requester"] = await self._has_viewed(
                    story_id, requester_id
                )
                
                stories.append(story_data)
        
        return stories

    async def delete_story(
        self,
        requester_id: str,
        story_id: str,
    ) -> None:
        """
        Delete a story (only owner can delete).

        Args:
            requester_id: User requesting deletion
            story_id: Story ID to delete

        Raises:
            NotFoundError: Story not found
            SynapseError: User not authorized to delete
        """
        logger.info(f"User {requester_id} deleting story {story_id}")
        
        # Find the story
        pattern = f"story:{self.server_name}:*:{story_id}"
        keys = await self._redis.keys(pattern)
        
        if not keys:
            raise NotFoundError("Story not found")
        
        key = keys[0]
        key_str = key.decode("utf-8") if isinstance(key, bytes) else key
        
        # Get story data to check ownership
        story_json = await self._redis.get(key_str)
        if not story_json:
            raise NotFoundError("Story not found")
        
        story_data = json.loads(story_json)
        
        # Check if requester is the owner
        if story_data["user_id"] != requester_id:
            raise SynapseError(
                403,
                "You can only delete your own stories",
                Codes.FORBIDDEN,
            )
        
        # Delete from Redis
        await self._redis.delete(key_str)
        
        # Remove from user's index
        index_key = f"story:index:{self.server_name}:{requester_id}"
        await self._redis.zrem(index_key, story_id)
        
        # Remove from cleanup index
        cleanup_key = f"story:cleanup_index:{self.server_name}"
        await self._redis.zrem(cleanup_key, story_id)
        
        # Delete view tracking
        views_key = f"story:views:{self.server_name}:{story_id}"
        await self._redis.delete(views_key)
        
        logger.info(f"Story {story_id} deleted successfully")

    async def track_view(
        self,
        story_id: str,
        viewer_id: str,
    ) -> None:
        """
        Track that a user viewed a story.

        Args:
            story_id: Story being viewed
            viewer_id: User viewing the story
        """
        logger.debug(f"User {viewer_id} viewing story {story_id}")
        
        # Check if story exists and get owner
        pattern = f"story:{self.server_name}:*:{story_id}"
        keys = await self._redis.keys(pattern)
        
        if not keys:
            raise NotFoundError("Story not found")
        
        # Get story data to check ownership
        key = keys[0]
        story_json = await self._redis.get(key)
        if not story_json:
            raise NotFoundError("Story not found")
        
        story_data = json.loads(story_json)
        
        # Don't track views if viewer is the story owner
        # (Like WhatsApp - you don't count as a viewer of your own story)
        if story_data["user_id"] == viewer_id:
            logger.debug(f"Skipping view tracking - {viewer_id} is the story owner")
            return
        
        # Add view with timestamp
        views_key = f"story:views:{self.server_name}:{story_id}"
        view_time = self._clock.time_msec()
        
        await self._redis.zadd(views_key, view_time, viewer_id)
        
        # Set TTL on views (same as story expiry)
        await self._redis.expire(views_key, STORY_EXPIRY_MS // 1000)  # Convert to seconds
        
        logger.debug(f"View tracked for story {story_id} by {viewer_id}")

    async def get_story_viewers(
        self,
        requester_id: str,
        story_id: str,
    ) -> List[JsonDict]:
        """
        Get list of users who viewed a story (only story owner can see this).

        Args:
            requester_id: User requesting viewer list
            story_id: Story ID

        Returns:
            List of viewer dictionaries with user_id and viewed_at
        """
        # Find the story and check ownership
        pattern = f"story:{self.server_name}:*:{story_id}"
        keys = await self._redis.keys(pattern)
        
        if not keys:
            raise NotFoundError("Story not found")
        
        key = keys[0]
        story_json = await self._redis.get(key)
        if not story_json:
            raise NotFoundError("Story not found")
        
        story_data = json.loads(story_json)
        
        # Only owner can see viewers
        if story_data["user_id"] != requester_id:
            raise SynapseError(
                403,
                "You can only see viewers of your own stories",
                Codes.FORBIDDEN,
            )
        
        # Get viewers
        views_key = f"story:views:{self.server_name}:{story_id}"
        viewers_data = await self._redis.zrange(
            views_key, 0, -1, withscores=True
        )
        
        viewers = []
        # zrange with withscores returns a flat list: [member, score, member, score, ...]
        if viewers_data:
            for i in range(0, len(viewers_data), 2):
                if i + 1 < len(viewers_data):  # Safety check
                    viewer_id = viewers_data[i]
                    if isinstance(viewer_id, bytes):
                        viewer_id = viewer_id.decode("utf-8")
                    
                    viewed_at = int(float(viewers_data[i + 1]))
                    
                    # Check if this viewer also liked the story
                    liked = await self._has_liked(story_id, viewer_id)
                    
                    viewers.append({
                        "user_id": viewer_id,
                        "viewed_at": viewed_at,
                        "liked": liked,  # WhatsApp-style: show heart next to name
                    })
        
        return viewers

    async def _get_view_count(self, story_id: str) -> int:
        """Get number of views for a story."""
        views_key = f"story:views:{self.server_name}:{story_id}"
        count = await self._redis.zcard(views_key)
        return count if count else 0

    async def _has_viewed(self, story_id: str, user_id: str) -> bool:
        """Check if a user has viewed a story."""
        views_key = f"story:views:{self.server_name}:{story_id}"
        score = await self._redis.zscore(views_key, user_id)
        return score is not None
    
    # ========== LIKES FUNCTIONALITY ==========
    
    async def like_story(
        self,
        story_id: str,
        user_id: str,
    ) -> int:
        """
        Like a story.
        
        Args:
            story_id: Story to like
            user_id: User liking the story
            
        Returns:
            Current like count
        """
        logger.debug(f"User {user_id} liking story {story_id}")
        
        # Verify story exists
        pattern = f"story:{self.server_name}:*:{story_id}"
        keys = await self._redis.keys(pattern)
        
        if not keys:
            raise NotFoundError("Story not found")
        
        # Add like
        likes_key = f"story:likes:{self.server_name}:{story_id}"
        like_time = self._clock.time_msec()
        
        # DUAL-WRITE: Save to PostgreSQL
        count = await self._store.like_story(
            story_id=story_id,
            user_id=user_id,
            liked_at=like_time,
        )
        
        # Save to Redis (cache)
        await self._redis.zadd(likes_key, like_time, user_id)
        
        # Set TTL (same as story expiry)
        await self._redis.expire(likes_key, STORY_EXPIRY_MS // 1000)
        
        # Get count from PostgreSQL (source of truth)
        logger.info(f"{user_id} liked story {story_id}, total likes: {count}")
        return count
    
    async def unlike_story(
        self,
        story_id: str,
        user_id: str,
    ) -> int:
        """
        Remove like from a story.
        
        Args:
            story_id: Story to unlike
            user_id: User unliking the story
            
        Returns:
            Current like count
        """
        logger.debug(f"User {user_id} unliking story {story_id}")
        
        likes_key = f"story:likes:{self.server_name}:{story_id}"
        
        # DUAL-WRITE: Remove from PostgreSQL
        count = await self._store.unlike_story(
            story_id=story_id,
            user_id=user_id,
        )
        
        # Remove from Redis (cache)
        await self._redis.zrem(likes_key, user_id)
        
        # Get count from PostgreSQL (source of truth)
        logger.info(f"{user_id} unliked story {story_id}, total likes: {count}")
        return count
    
    async def _get_like_count(self, story_id: str) -> int:
        """Get total like count for a story."""
        likes_key = f"story:likes:{self.server_name}:{story_id}"
        count = await self._redis.zcard(likes_key)
        return count if count else 0
    
    async def _has_liked(self, story_id: str, user_id: str) -> bool:
        """Check if user has liked a story."""
        likes_key = f"story:likes:{self.server_name}:{story_id}"
        score = await self._redis.zscore(likes_key, user_id)
        return score is not None

    async def _add_to_cleanup_index(
        self,
        story_id: str,
        expires_at: int,
    ) -> None:
        """Add story to cleanup index for background job."""
        cleanup_key = f"story:cleanup_index:{self.server_name}"
        await self._redis.zadd(cleanup_key, expires_at, story_id)

    @wrap_as_background_process("cleanup_expired_story_media")
    async def _cleanup_expired_story_media(self) -> None:
        """
        Background job to clean up expired stories.
        KEEPS metadata in PostgreSQL (soft delete for analytics)
        DELETES media files (saves storage costs)
        DELETES from Redis cache
        Runs every hour.
        """
        logger.info("Running story cleanup job")
        
        current_time = self._clock.time_msec()
        deleted_count = 0
        
        try:
            # STEP 1: Get expired stories with media URLs
            expired_stories = await self._store.get_expired_stories_with_media(current_time)
            
            if expired_stories:
                logger.info(f"Found {len(expired_stories)} expired stories to clean up")
                
                # STEP 2: Delete media files (saves storage costs!)
                media_ids_to_delete = []
                for story in expired_stories:
                    try:
                        # Extract media_id from mxc:// URL
                        # Format: mxc://server/media_id
                        media_url = story['media_url']
                        if media_url.startswith("mxc://"):
                            parts = media_url[6:].split("/", 1)
                            if len(parts) == 2:
                                server, media_id = parts
                                # Only delete local media (from our server)
                                if server == self.server_name:
                                    media_ids_to_delete.append(media_id)
                                    logger.debug(f"Queued media {media_id} for deletion")
                    except Exception as e:
                        logger.warning(f"Failed to parse media URL for story {story['story_id']}: {e}")
                
                # Delete all media files in batch
                if media_ids_to_delete:
                    try:
                        deleted_media, total = await self._media_repo.delete_local_media_ids(media_ids_to_delete)
                        logger.info(f"Deleted {len(deleted_media)} media files from disk (freed storage space)")
                    except Exception as e:
                        logger.error(f"Failed to delete media files: {e}")

                
                # STEP 3: Mark stories as deleted in PostgreSQL (SOFT DELETE - keeps metadata!)
                marked = await self._store.mark_stories_deleted(current_time)
                logger.info(f"Marked {marked} stories as deleted in PostgreSQL (metadata preserved)")
                deleted_count += marked
            
            # STEP 4: Delete from Redis cache
            cleanup_key = f"story:cleanup_index:{self.server_name}"
            expired_ids = await self._redis.zrangebyscore(
                cleanup_key,
                min=0,
                max=current_time,
                start=0,
                num=100,  # Process 100 at a time
            )
            
            for story_id_bytes in expired_ids:
                story_id = story_id_bytes.decode("utf-8") if isinstance(story_id_bytes, bytes) else story_id_bytes
                
                try:
                    # Delete story from Redis
                    pattern = f"story:{self.server_name}:*:{story_id}"
                    keys = await self._redis.keys(pattern)
                    
                    for key in keys:
                        await self._redis.delete(key)
                    
                    # Remove from cleanup index
                    await self._redis.zrem(cleanup_key, story_id)
                    
                    # Delete associated views and likes from Redis
                    views_key = f"story:views:{self.server_name}:{story_id}"
                    likes_key = f"story:likes:{self.server_name}:{story_id}"
                    await self._redis.delete(views_key)
                    await self._redis.delete(likes_key)
                    
                    logger.debug(f"Cleaned up Redis data for story {story_id}")
                
                except Exception as e:
                    logger.warning(f"Failed to cleanup Redis for story {story_id}: {e}")
            
            if deleted_count > 0:
                logger.info(f"Story cleanup complete: {deleted_count} stories processed")
        
        except Exception as e:
            logger.error(f"Story cleanup job failed: {e}")
