"""Animation, Timeline, Keyframes, and Takes domain handlers."""

from __future__ import annotations

from typing import Any

from ..dispatcher import RpcError, register_handler
from ..protocol import INVALID_PARAMS


def _hou() -> Any:
    import hou  # type: ignore

    return hou


def _require_parm(node_path: str, parm_name: str) -> Any:
    hou = _hou()
    node = hou.node(node_path)
    if node is None:
        raise RpcError(INVALID_PARAMS, f"Node not found: {node_path}")
    parm = node.parm(parm_name)
    if parm is None:
        raise RpcError(INVALID_PARAMS, f"Scalar parameter '{parm_name}' not found on {node_path}")
    return parm


@register_handler(
    "anim.get_timeline",
    mutating=False,
    domain="animation",
    description="Get current frame, FPS, frame range, and playback range.",
)
def get_timeline() -> dict[str, Any]:
    hou = _hou()
    fstart, fend = hou.playbar.frameRange()
    pstart, pend = hou.playbar.playbackRange()
    return {
        "frame": float(hou.frame()),
        "fps": float(hou.fps()),
        "frame_range": [float(fstart), float(fend)],
        "playback_range": [float(pstart), float(pend)],
        "is_playing": bool(hou.playbar.isPlaying()) if hasattr(hou.playbar, "isPlaying") else False,
    }


@register_handler(
    "anim.set_timeline",
    mutating=True,
    domain="animation",
    description="Set current frame, FPS, global frame range, and/or playback range.",
)
def set_timeline(
    frame: float | None = None,
    fps: float | None = None,
    frame_range: list[float] | None = None,
    playback_range: list[float] | None = None,
) -> dict[str, Any]:
    hou = _hou()
    if fps is not None:
        hou.setFps(float(fps))
    if frame_range and len(frame_range) >= 2:
        hou.playbar.setFrameRange(float(frame_range[0]), float(frame_range[1]))
    if playback_range and len(playback_range) >= 2:
        hou.playbar.setPlaybackRange(float(playback_range[0]), float(playback_range[1]))
    if frame is not None:
        hou.setFrame(float(frame))
    return get_timeline()


@register_handler(
    "anim.playback",
    mutating=True,
    domain="animation",
    description="Control timeline playback: play, reverse, stop, or jump_to_frame.",
)
def playback(action: str = "stop", frame: float | None = None) -> dict[str, Any]:
    hou = _hou()
    act = action.lower()
    if act == "play":
        hou.playbar.play()
    elif act == "reverse":
        hou.playbar.reverse()
    elif act == "stop":
        hou.playbar.stop()
    elif act == "jump_to_frame":
        if frame is None:
            raise RpcError(INVALID_PARAMS, "'frame' is required for jump_to_frame")
        hou.setFrame(float(frame))
    else:
        raise RpcError(INVALID_PARAMS, f"Unknown playback action '{action}'")
    return get_timeline()


@register_handler(
    "anim.keyframe_set",
    mutating=True,
    domain="animation",
    description="Set a keyframe on a scalar parameter at a given frame and value.",
)
def keyframe_set(
    node_path: str,
    parm_name: str,
    frame: float,
    value: float,
    expression: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    parm = _require_parm(node_path, parm_name)
    kf = hou.Keyframe()
    kf.setFrame(float(frame))
    kf.setValue(float(value))
    if expression is not None:
        kf.setExpression(expression)
    parm.setKeyframe(kf)
    return {
        "node": node_path,
        "parm": parm_name,
        "frame": float(frame),
        "value": float(value),
    }


@register_handler(
    "anim.keyframe_delete",
    mutating=True,
    domain="animation",
    description="Delete a keyframe at a specific frame (or all keyframes if frame is None).",
)
def keyframe_delete(
    node_path: str,
    parm_name: str,
    frame: float | None = None,
) -> dict[str, Any]:
    parm = _require_parm(node_path, parm_name)
    if frame is None:
        parm.deleteAllKeyframes()
        return {"node": node_path, "parm": parm_name, "deleted": "all"}
    parm.deleteKeyframeAtFrame(float(frame))
    return {"node": node_path, "parm": parm_name, "deleted_frame": float(frame)}


@register_handler(
    "anim.keyframe_list",
    mutating=False,
    domain="animation",
    description="List all keyframes (frame, value, expression) on a parameter.",
)
def keyframe_list(node_path: str, parm_name: str) -> dict[str, Any]:
    parm = _require_parm(node_path, parm_name)
    kfs = []
    for k in parm.keyframes():
        kfs.append(
            {
                "frame": float(k.frame()),
                "value": float(k.value()),
                "expression": k.expression() if hasattr(k, "expression") else None,
            }
        )
    return {"node": node_path, "parm": parm_name, "count": len(kfs), "keyframes": kfs}


@register_handler(
    "anim.takes_manage",
    mutating=True,
    domain="animation",
    description="List, create, or switch Houdini Takes.",
)
def takes_manage(
    action: str = "list",
    take_name: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    act = action.lower()
    if act == "list":
        cur = hou.takes.currentTake()
        return {
            "current": cur.name(),
            "takes": [t.name() for t in hou.takes.takes()],
        }
    if act == "create":
        if not take_name:
            raise RpcError(INVALID_PARAMS, "'take_name' is required")
        t = hou.takes.currentTake().addChildTake(take_name)
        hou.takes.setCurrentTake(t)
        return {"current": t.name()}
    if act == "switch":
        if not take_name:
            raise RpcError(INVALID_PARAMS, "'take_name' is required")
        t = hou.takes.findTake(take_name)
        if t is None:
            raise RpcError(INVALID_PARAMS, f"Take not found: {take_name}")
        hou.takes.setCurrentTake(t)
        return {"current": t.name()}
    raise RpcError(INVALID_PARAMS, f"Unknown takes action '{action}'")
