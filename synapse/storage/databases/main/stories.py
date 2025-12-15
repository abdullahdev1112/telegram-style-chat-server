#
# This file is licensed under the Affero General Public License (AGPL) version 3.
#
# Copyright (C) 2025 New Vector, Ltd
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# See the GNU Affero General Public License for more details:
# <https://www.gnu.org/licenses/agpl-3.0.html>.

import logging
from typing import Dict, List, Optional

from synapse.storage._base import SQLBaseStore
from synapse.storage.database import LoggingTransaction

logger = logging.getLogger(__name__)


class StoriesStore(SQLBaseStore):
    """Database storage for stories."""

    async def create_story(
        self,
        story_id: str,
        user_id: str,
        media_url: str,
        text_overlay: Optional[str],
        visibility: str,
        created_at: int,
        expires_at: int,
    ) -> None:
        """Insert a new story.

        Args:
            story_id: The story identifier
            user_id: The user creating the story
            media_url: The media URL
            text_overlay: Optional text overlay
            visibility: Story visibility setting
            created_at: Creation timestamp
            expires_at: Expiration timestamp
        """
        await self.db_pool.simple_insert(
            table="stories",
            values={
                "story_id": story_id,
                "user_id": user_id,
                "media_url": media_url,
                "text_overlay": text_overlay,
                "visibility": visibility,
                "created_at": created_at,
                "expires_at": expires_at,
                "deleted": False,
            },
            desc="create_story",
        )

    async def get_stories_for_users(
        self,
        user_ids: List[str],
        current_time: int,
        limit: int = 20,
    ) -> List[Dict]:
        """Get active stories from specific users.

        Args:
            user_ids: List of user IDs to get stories from
            current_time: Current timestamp
            limit: Maximum number of stories to return

        Returns:
            List of story dictionaries
        """
        if not user_ids:
            return []

        sql = """
            SELECT story_id, user_id, media_url, text_overlay,
                   visibility, created_at, expires_at
            FROM stories
            WHERE user_id = ANY(?)
              AND deleted = FALSE
              AND expires_at > ?
            ORDER BY created_at DESC
            LIMIT ?
        """

        rows = await self.db_pool.execute(
            "get_stories_for_users",
            sql,
            user_ids,
            current_time,
            limit,
        )

        return [dict(row) for row in rows]

    async def get_story(self, story_id: str) -> Optional[Dict]:
        """Get a single story.

        Args:
            story_id: The story identifier

        Returns:
            Story dictionary or None
        """
        return await self.db_pool.simple_select_one(
            table="stories",
            keyvalues={"story_id": story_id, "deleted": False},
            retcols=[
                "story_id",
                "user_id",
                "media_url",
                "text_overlay",
                "visibility",
                "created_at",
                "expires_at",
            ],
            allow_none=True,
            desc="get_story",
        )

    async def delete_story(self, story_id: str) -> None:
        """Soft delete a story.

        Args:
            story_id: The story identifier
        """
        await self.db_pool.simple_update(
            table="stories",
            keyvalues={"story_id": story_id},
            updatevalues={"deleted": True},
            desc="delete_story",
        )

    async def track_view(
        self,
        story_id: str,
        viewer_id: str,
        viewed_at: int,
    ) -> None:
        """Track that a user viewed a story.

        Args:
            story_id: The story identifier
            viewer_id: The user who viewed
            viewed_at: View timestamp
        """
        await self.db_pool.simple_upsert(
            table="story_views",
            keyvalues={"story_id": story_id, "viewer_id": viewer_id},
            values={"viewed_at": viewed_at},
            desc="track_view",
        )

    async def get_story_viewers(self, story_id: str) -> List[Dict]:
        """Get all viewers for a story.

        Args:
            story_id: The story identifier

        Returns:
            List of viewer dictionaries
        """
        rows = await self.db_pool.simple_select_list(
            table="story_views",
            keyvalues={"story_id": story_id},
            retcols=["viewer_id", "viewed_at"],
            desc="get_story_viewers",
        )

        return [
            {"user_id": row["viewer_id"], "viewed_at": row["viewed_at"]} for row in rows
        ]

    async def get_view_count(self, story_id: str) -> int:
        """Get view count for a story.

        Args:
            story_id: The story identifier

        Returns:
            Number of views
        """
        sql = "SELECT COUNT(*) FROM story_views WHERE story_id = ?"

        rows = await self.db_pool.execute(
            "get_view_count",
            sql,
            story_id,
        )

        return rows[0][0] if rows else 0

    async def has_viewed(self, story_id: str, viewer_id: str) -> bool:
        """Check if user has viewed a story.

        Args:
            story_id: The story identifier
            viewer_id: The user to check

        Returns:
            True if viewed, False otherwise
        """
        row = await self.db_pool.simple_select_one_onecol(
            table="story_views",
            keyvalues={"story_id": story_id, "viewer_id": viewer_id},
            retcol="viewer_id",
            allow_none=True,
            desc="has_viewed",
        )
        return row is not None

    async def like_story(
        self,
        story_id: str,
        user_id: str,
        liked_at: int,
    ) -> int:
        """Like a story.

        Args:
            story_id: The story identifier
            user_id: The user liking the story
            liked_at: Like timestamp

        Returns:
            Total like count
        """
        await self.db_pool.simple_upsert(
            table="story_likes",
            keyvalues={"story_id": story_id, "user_id": user_id},
            values={"liked_at": liked_at},
            desc="like_story",
        )

        return await self.get_like_count(story_id)

    async def unlike_story(
        self,
        story_id: str,
        user_id: str,
    ) -> int:
        """Unlike a story.

        Args:
            story_id: The story identifier
            user_id: The user unliking the story

        Returns:
            Total like count
        """
        await self.db_pool.simple_delete(
            table="story_likes",
            keyvalues={"story_id": story_id, "user_id": user_id},
            desc="unlike_story",
        )

        return await self.get_like_count(story_id)

    async def get_like_count(self, story_id: str) -> int:
        """Get like count for a story.

        Args:
            story_id: The story identifier

        Returns:
            Number of likes
        """
        sql = "SELECT COUNT(*) FROM story_likes WHERE story_id = ?"

        rows = await self.db_pool.execute(
            "get_like_count",
            sql,
            story_id,
        )

        return rows[0][0] if rows else 0

    async def has_liked(self, story_id: str, user_id: str) -> bool:
        """Check if user has liked a story.

        Args:
            story_id: The story identifier
            user_id: The user to check

        Returns:
            True if liked, False otherwise
        """
        row = await self.db_pool.simple_select_one_onecol(
            table="story_likes",
            keyvalues={"story_id": story_id, "user_id": user_id},
            retcol="user_id",
            allow_none=True,
            desc="has_liked",
        )
        return row is not None

    async def get_expired_stories_with_media(
        self, current_time: int
    ) -> List[Dict]:
        """Get expired stories with their media URLs for cleanup.
        
        Args:
            current_time: Current timestamp in milliseconds
            
        Returns:
            List of dicts with story_id and media_url
        """
        rows = await self.db_pool.simple_select_list(
            table="stories",
            keyvalues={"deleted": False},
            retcols=["story_id", "media_url", "expires_at"],
            desc="get_expired_stories_with_media",
        )
        
        # Filter expired stories
        return [row for row in rows if row["expires_at"] < current_time]
    
    async def mark_stories_deleted(self, current_time: int) -> int:
        """Mark expired stories as deleted (soft delete).
        Keeps metadata for analytics but marks as deleted.
        
        Args:
            current_time: Current timestamp in milliseconds
            
        Returns:
            Number of stories marked as deleted
        """
        def mark_deleted_txn(txn: LoggingTransaction) -> int:
            sql = """
                UPDATE stories
                SET deleted = TRUE
                WHERE expires_at < ? AND deleted = FALSE
            """
            txn.execute(sql, (current_time,))
            return txn.rowcount
        
        return await self.db_pool.runInteraction(
            "mark_stories_deleted",
            mark_deleted_txn,
        )
