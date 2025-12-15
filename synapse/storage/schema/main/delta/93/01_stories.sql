--
-- This file is licensed under the Affero General Public License (AGPL) version 3.
--
-- Copyright (C) 2025 New Vector, Ltd
--
-- This program is free software: you can redistribute it and/or modify
-- it under the terms of the GNU Affero General Public License as
-- published by the Free Software Foundation, either version 3 of the
-- License, or (at your option) any later version.
--
-- See the GNU Affero General Public License for more details:
-- <https://www.gnu.org/licenses/agpl-3.0.html>.

-- Stories feature tables

CREATE TABLE stories (
    story_id TEXT NOT NULL PRIMARY KEY,
    user_id TEXT NOT NULL,
    media_url TEXT NOT NULL,
    text_overlay TEXT,
    visibility TEXT NOT NULL DEFAULT 'followers',
    created_at BIGINT NOT NULL,
    expires_at BIGINT NOT NULL,
    deleted BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX stories_user_id ON stories(user_id, created_at DESC);
CREATE INDEX stories_expires_at ON stories(expires_at) WHERE deleted = FALSE;
CREATE INDEX stories_active ON stories(user_id, deleted, expires_at);

-- Story views tracking
CREATE TABLE story_views (
    story_id TEXT NOT NULL REFERENCES stories(story_id) ON DELETE CASCADE,
    viewer_id TEXT NOT NULL,
    viewed_at BIGINT NOT NULL,
    PRIMARY KEY (story_id, viewer_id)
);

CREATE INDEX story_views_story_id ON story_views(story_id, viewed_at DESC);
CREATE INDEX story_views_viewer_id ON story_views(viewer_id, viewed_at DESC);

-- Story likes tracking  
CREATE TABLE story_likes (
    story_id TEXT NOT NULL REFERENCES stories(story_id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    liked_at BIGINT NOT NULL,
    PRIMARY KEY (story_id, user_id)
);

CREATE INDEX story_likes_story_id ON story_likes(story_id, liked_at DESC);
CREATE INDEX story_likes_user_id ON story_likes(user_id, liked_at DESC);
