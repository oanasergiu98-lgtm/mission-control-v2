"""Tests for Instagram, TikTok, Fanvue publishers, unified Inbox, and ListPosts."""

from __future__ import annotations

from pathlib import Path
import pytest
from modules.social.fanvue import publish_to_fanvue, start_oauth_flow
from modules.social.inbox import seed_demo_inbox
from modules.social.instagram import publish_to_instagram
from modules.social.tiktok import publish_to_tiktok
from orchestrator import db_social
from orchestrator.config import Settings
from orchestrator.generated import mission_control_pb2 as pb
from tests.conftest import GrpcEnv


def _settings_for(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        allowed_roots=str(tmp_path),
        sqlite_path=str(tmp_path / "social.db"),
        fanvue_client_id="fv_test_client",
    )


def test_social_publishers_dry_run_and_missing_file(tmp_path: Path) -> None:
    settings = _settings_for(tmp_path)
    img = tmp_path / "post.jpg"
    img.write_bytes(b"\xff\xd8\xff\xe0test")

    ig = publish_to_instagram(settings, "photo", [str(img)], "IG caption")
    tt = publish_to_tiktok(settings, [str(img)], "TikTok caption")
    fv = publish_to_fanvue(settings, [str(img)], "Fanvue caption")

    assert ig["ok"] is True and ig["dry_run"] is True and ig["remote_id"].startswith("ig_dryrun_")
    assert tt["ok"] is True and tt["dry_run"] is True and tt["remote_id"].startswith("dry_tt_")
    assert fv["ok"] is True and fv["dry_run"] is True and fv["remote_id"].startswith("fv_dryrun_")

    missing = tmp_path / "nope.jpg"
    with pytest.raises(FileNotFoundError):
        publish_to_instagram(settings, "photo", [str(missing)], "x")
    with pytest.raises(FileNotFoundError):
        publish_to_tiktok(settings, [str(missing)], "x")
    with pytest.raises(FileNotFoundError):
        publish_to_fanvue(settings, [str(missing)], "x")


def test_fanvue_pkce_oauth_url(tmp_path: Path) -> None:
    settings = _settings_for(tmp_path)
    url = start_oauth_flow(settings, "https://example.com/callback")
    assert url.startswith("https://auth.fanvue.com/oauth2/auth?")
    assert "code_challenge_method=S256" in url
    assert "client_id=fv_test_client" in url


async def test_inbox_sync_list_reply_and_posts_filter(grpc_env: GrpcEnv, stub) -> None:
    seeded = await seed_demo_inbox(grpc_env.runtime.db)
    assert len(seeded) == 3

    sync_res = await stub.SyncInbox(
        pb.SyncInboxRequest(platform=pb.SOCIAL_PLATFORM_ALL),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert sync_res.fetched_count == 0
    assert len(sync_res.errors) == 0

    listed = await stub.ListInbox(
        pb.ListInboxRequest(status_filter="pending"),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert len(listed.items) == 3

    single_id = seeded[0]["item_id"]
    single_reply = await stub.ReplyInbox(
        pb.ReplyInboxRequest(item_id=single_id, custom_reply_text="Mulțumesc!", auto_send=True),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert single_reply.ok is True and single_reply.processed_count == 1

    all_reply = await stub.ReplyInbox(
        pb.ReplyInboxRequest(reply_all=True, platform=pb.SOCIAL_PLATFORM_ALL, auto_send=True),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert all_reply.ok is True and all_reply.processed_count == 2

    replied = await stub.ListInbox(
        pb.ListInboxRequest(status_filter="replied"),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert len(replied.items) == 3

    await db_social.create_post(
        grpc_env.runtime.db,
        {"platform": pb.SOCIAL_PLATFORM_TIKTOK, "post_type": "video", "caption": "TT post", "status": "draft"},
    )
    await db_social.create_post(
        grpc_env.runtime.db,
        {"platform": pb.SOCIAL_PLATFORM_FANVUE, "post_type": "photo", "caption": "FV post", "status": "draft"},
    )
    tt_posts = await stub.ListPosts(
        pb.ListPostsRequest(platform=pb.SOCIAL_PLATFORM_TIKTOK),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert len(tt_posts.posts) == 1
    assert tt_posts.posts[0].caption == "TT post"
