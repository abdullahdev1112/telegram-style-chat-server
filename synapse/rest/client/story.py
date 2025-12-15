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
REST API endpoints for story/status functionality.
"""

import logging
import re
from typing import TYPE_CHECKING, Tuple

from synapse.api.errors import AuthError, NotFoundError, SynapseError
from synapse.http.server import HttpServer
from synapse.http.servlet import RestServlet, parse_integer, parse_json_object_from_request
from synapse.http.site import SynapseRequest
from synapse.types import JsonDict

if TYPE_CHECKING:
    from synapse.server import HomeServer

logger = logging.getLogger(__name__)


class StoryUploadServlet(RestServlet):
    """
    Upload a new story.
    
    POST /_matrix/client/v3/stories
    {
        "media_url": "mxc://server/media_id",
        "text_overlay": "Hello world!",
        "visibility": "followers"  // optional, defaults to "followers"
    }
    
    Response:
    {
        "story_id": "...",
        "created_at": 1733900200000,
        "expires_at": 1733986600000
    }
    """
    
    PATTERNS = [
        re.compile("^/_matrix/client/v3/stories$")
    ]
    
    def __init__(self, hs: "HomeServer"):
        super().__init__()
        self.auth = hs.get_auth()
        self.story_handler = hs.get_story_handler()
    
    async def on_POST(self, request: SynapseRequest) -> Tuple[int, JsonDict]:
        """Handle story upload."""
        requester = await self.auth.get_user_by_req(request)
        body = parse_json_object_from_request(request)
        
        # Validate required fields
        media_url = body.get("media_url")
        if not media_url:
            return 400, {"error": "media_url is required"}
        
        # Optional fields
        text_overlay = body.get("text_overlay")
        visibility = body.get("visibility", "followers")
        
        # Upload story
        result = await self.story_handler.upload_story(
            user_id=requester.user.to_string(),
            media_url=media_url,
            text_overlay=text_overlay,
            visibility=visibility,
        )
        
        return 200, result


class StoryListServlet(RestServlet):
    """
    Get stories from all users (or followed users).
    
    GET /_matrix/client/v3/stories?limit=20
    
    Response:
    {
        "stories": [
            {
                "story_id": "...",
                "user_id": "@user:server",
                "media_url": "mxc://...",
                "text_overlay": "Hello!",
                "created_at": 1733900200000,
                "expires_at": 1733986600000,
                "visibility": "followers",
                "view_count": 5,
                "viewed_by_requester": true
            },
            ...
        ]
    }
    """
    
    PATTERNS = [
        re.compile("^/_matrix/client/v3/stories$")
    ]
    
    def __init__(self, hs: "HomeServer"):
        super().__init__()
        self.auth = hs.get_auth()
        self.story_handler = hs.get_story_handler()
    
    async def on_GET(self, request: SynapseRequest) -> Tuple[int, JsonDict]:
        """Get list of stories."""
        requester = await self.auth.get_user_by_req(request)
        
        # Get limit from query params (default: 20)
        limit = parse_integer(request, "limit", default=20)
        
        stories = await self.story_handler.get_stories_list(
            requester_id=requester.user.to_string(),
            limit=limit,
        )
        
        return 200, {"stories": stories}


class UserStoriesServlet(RestServlet):
    """
    Get stories for a specific user.
    
    GET /_matrix/client/v3/stories/{user_id}
    
    Response:
    {
        "stories": [...]
    }
    """
    
    PATTERNS = [
        re.compile("^/_matrix/client/v3/stories/(?P<user_id>[^/]*)$")
    ]
    
    def __init__(self, hs: "HomeServer"):
        super().__init__()
        self.auth = hs.get_auth()
        self.story_handler = hs.get_story_handler()
    
    async def on_GET(
        self,
        request: SynapseRequest,
        user_id: str,
    ) -> Tuple[int, JsonDict]:
        """Get stories for a specific user."""
        requester = await self.auth.get_user_by_req(request)
        
        stories = await self.story_handler.get_user_stories(
            user_id=user_id,
            requester_id=requester.user.to_string(),
        )
        
        return 200, {"stories": stories}


class StoryDeleteServlet(RestServlet):
    """
    Delete a story.
    
    DELETE /_matrix/client/v3/story/{story_id}
    (Note: singular "story" to avoid conflict with GET /stories/{user_id})
    
    Response:
    {}
    """
    
    PATTERNS = [
        re.compile("^/_matrix/client/v3/story/(?P<story_id>[^/]*)$")
    ]
    
    def __init__(self, hs: "HomeServer"):
        super().__init__()
        self.auth = hs.get_auth()
        self.story_handler = hs.get_story_handler()
    
    async def on_DELETE(
        self,
        request: SynapseRequest,
        story_id: str,
    ) -> Tuple[int, JsonDict]:
        """Delete a story."""
        requester = await self.auth.get_user_by_req(request)
        
        await self.story_handler.delete_story(
            requester_id=requester.user.to_string(),
            story_id=story_id,
        )
        
        return 200, {
            "success": True,
            "message": "Story deleted successfully",
            "story_id": story_id
        }


class StoryViewServlet(RestServlet):
    """
    Track a story view.
    
    POST /_matrix/client/v3/stories/{story_id}/view
    
    Response:
    {}
    """
    
    PATTERNS = [
        re.compile("^/_matrix/client/v3/stories/(?P<story_id>[^/]*)/view$")
    ]
    
    def __init__(self, hs: "HomeServer"):
        super().__init__()
        self.auth = hs.get_auth()
        self.story_handler = hs.get_story_handler()
    
    async def on_POST(
        self,
        request: SynapseRequest,
        story_id: str,
    ) -> Tuple[int, JsonDict]:
        """Track story view."""
        requester = await self.auth.get_user_by_req(request)
        
        await self.story_handler.track_view(
            story_id=story_id,
            viewer_id=requester.user.to_string(),
        )
        
        return 200, {
            "success": True,
            "message": "View tracked successfully"
        }


class StoryViewersServlet(RestServlet):
    """
    Get list of users who viewed a story (only owner can see).
    
    GET /_matrix/client/v3/stories/{story_id}/viewers
    
    Response:
    {
        "viewers": [
            {
                "user_id": "@user:server",
                "viewed_at": 1733900200000
            },
            ...
        ]
    }
    """
    
    PATTERNS = [
        re.compile("^/_matrix/client/v3/stories/(?P<story_id>[^/]*)/viewers$")
    ]
    
    def __init__(self, hs: "HomeServer"):
        super().__init__()
        self.auth = hs.get_auth()
        self.story_handler = hs.get_story_handler()
    
    async def on_GET(
        self,
        request: SynapseRequest,
        story_id: str,
    ) -> Tuple[int, JsonDict]:
        """Get story viewers."""
        requester = await self.auth.get_user_by_req(request)
        
        viewers = await self.story_handler.get_story_viewers(
            requester_id=requester.user.to_string(),
            story_id=story_id,
        )
        
        return 200, {"viewers": viewers}


class StoryLikeServlet(RestServlet):
    """
    Like or unlike a story (WhatsApp-style heart icon).
    
    POST /_matrix/client/v3/stories/{story_id}/like - Like story
    DELETE /_matrix/client/v3/stories/{story_id}/like - Unlike story
    """
    
    PATTERNS = [
        re.compile("^/_matrix/client/v3/stories/(?P<story_id>[^/]*)/like$")
    ]
    
    def __init__(self, hs: "HomeServer"):
        super().__init__()
        self.auth = hs.get_auth()
        self.story_handler = hs.get_story_handler()
    
    async def on_POST(
        self,
        request: SynapseRequest,
        story_id: str,
    ) -> Tuple[int, JsonDict]:
        """Like a story."""
        requester = await self.auth.get_user_by_req(request)
        
        like_count = await self.story_handler.like_story(
            story_id=story_id,
            user_id=requester.user.to_string(),
        )
        
        return 200, {
            "success": True,
            "liked": True,
            "like_count": like_count
        }
    
    async def on_DELETE(
        self,
        request: SynapseRequest,
        story_id: str,
    ) -> Tuple[int, JsonDict]:
        """Unlike a story."""
        requester = await self.auth.get_user_by_req(request)
        
        like_count = await self.story_handler.unlike_story(
            story_id=story_id,
            user_id=requester.user.to_string(),
        )
        
        return 200, {
            "success": True,
            "liked": False,
            "like_count": like_count
        }


def register_servlets(hs: "HomeServer", http_server: HttpServer) -> None:
    """Register all story-related servlets."""
    StoryUploadServlet(hs).register(http_server)
    StoryListServlet(hs).register(http_server)
    UserStoriesServlet(hs).register(http_server)
    StoryDeleteServlet(hs).register(http_server)
    StoryViewServlet(hs).register(http_server)
    StoryViewersServlet(hs).register(http_server)
    StoryLikeServlet(hs).register(http_server)  # WhatsApp-style likes
    
    logger.info("Story servlets registered successfully")
