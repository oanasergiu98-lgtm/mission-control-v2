"""Tests for Human-in-the-Loop approvals workflow."""

from __future__ import annotations

import json
from orchestrator.generated import mission_control_pb2 as pb
from tests.conftest import GrpcEnv


async def test_approval_create_list_edit_approve_and_reject(grpc_env: GrpcEnv, stub) -> None:
    ack = await stub.SendCommand(
        pb.CommandRequest(text="Postare IG test", session_id="s-apr", require_approval=True),
        metadata=grpc_env.meta,
        timeout=5,
    )

    approval_id = ""
    async for evt in stub.StreamEvents(
        pb.StreamEventsRequest(task_id=ack.task_id),
        metadata=grpc_env.meta,
        timeout=5,
    ):
        if evt.status == pb.TASK_STATUS_AWAITING_APPROVAL:
            approval_id = json.loads(evt.payload_json)["approval_id"]
            break
    assert approval_id

    listed = await stub.ListApprovals(
        pb.ListApprovalsRequest(status_filter=pb.APPROVAL_STATUS_PENDING),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert any(item.approval_id == approval_id for item in listed.items)

    edited = await stub.ResolveApproval(
        pb.ResolveApprovalRequest(
            approval_id=approval_id,
            decision=pb.APPROVAL_DECISION_EDIT_AND_APPROVE,
            edited_payload_json='{"text":"Caption editat"}',
            note="OK",
        ),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert edited.status == pb.APPROVAL_STATUS_APPROVED
    assert edited.payload_json == '{"text":"Caption editat"}'

    # Create a second approval and reject it
    ack2 = await stub.SendCommand(
        pb.CommandRequest(text="Postare respinsa", session_id="s-apr2", require_approval=True),
        metadata=grpc_env.meta,
        timeout=5,
    )
    apr2 = ""
    async for evt in stub.StreamEvents(
        pb.StreamEventsRequest(task_id=ack2.task_id),
        metadata=grpc_env.meta,
        timeout=5,
    ):
        if evt.status == pb.TASK_STATUS_AWAITING_APPROVAL:
            apr2 = json.loads(evt.payload_json)["approval_id"]
            break

    rejected = await stub.ResolveApproval(
        pb.ResolveApprovalRequest(approval_id=apr2, decision=pb.APPROVAL_DECISION_REJECT, note="Nu acum"),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert rejected.status == pb.APPROVAL_STATUS_REJECTED


async def test_approved_social_post_creates_published_post(grpc_env: GrpcEnv, stub, tmp_path) -> None:
    img = tmp_path / "sample.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    grpc_env.runtime.worker._settings.allowed_roots = str(tmp_path)
    apr_row = await grpc_env.runtime.db.create_approval(
        {
            "approval_id": "apr_social_1",
            "task_id": "t_social_1",
            "kind": "social_post",
            "platform": pb.SOCIAL_PLATFORM_INSTAGRAM,
            "summary": "Postare IG demo",
            "payload_json": json.dumps(
                {
                    "platform": pb.SOCIAL_PLATFORM_INSTAGRAM,
                    "post_type": "photo",
                    "caption": "Hello dry run",
                    "media_paths": [str(img)],
                }
            ),
            "status": pb.APPROVAL_STATUS_PENDING,
        }
    )
    resolved = await stub.ResolveApproval(
        pb.ResolveApprovalRequest(
            approval_id=apr_row["approval_id"],
            decision=pb.APPROVAL_DECISION_APPROVE,
        ),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert resolved.status == pb.APPROVAL_STATUS_APPROVED

    posts_resp = await stub.ListPosts(
        pb.ListPostsRequest(platform=pb.SOCIAL_PLATFORM_INSTAGRAM),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert len(posts_resp.posts) == 1
    assert posts_resp.posts[0].status == "published"
    assert posts_resp.posts[0].remote_id.startswith("ig_dryrun_")
