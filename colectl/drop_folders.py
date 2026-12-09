import os
from pathlib import Path

from colectl.models import WorkflowKind

WORKFLOW_INBOXES = (
    WorkflowKind.UPSCALE.value,
    WorkflowKind.VOICE.value,
    WorkflowKind.SHORTS.value,
    WorkflowKind.INVOICES.value,
    WorkflowKind.VIDEO_EDIT.value,
    WorkflowKind.BLENDER3D.value,
)


class DropFolderManager:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.inbox_root = data_dir / "inbox"
        self.outbox_root = data_dir / "outbox"

    def init_folders(self) -> None:
        for base in (self.data_dir, self.inbox_root, self.outbox_root):
            base.mkdir(parents=True, exist_ok=True)
            os.chmod(base, 0o700)
        for wf in WORKFLOW_INBOXES:
            wf_dir = self.inbox_root / wf
            wf_dir.mkdir(parents=True, exist_ok=True)
            os.chmod(wf_dir, 0o700)

    def scan_inbox(self, workflow: WorkflowKind | None = None) -> dict[str, list[str]]:
        self.init_folders()
        targets = (workflow.value,) if workflow is not None else WORKFLOW_INBOXES
        result: dict[str, list[str]] = {}
        for wf in targets:
            wf_dir = self.inbox_root / wf
            if wf_dir.is_dir():
                files = sorted(str(p) for p in wf_dir.iterdir() if p.is_file() and not p.name.startswith("."))
            else:
                files = []
            result[wf] = files
        return result

    def make_job_outbox(self, job_id: str) -> Path:
        self.init_folders()
        out = self.outbox_root / job_id
        out.mkdir(parents=True, exist_ok=True)
        os.chmod(out, 0o700)
        return out

    def shred_path(self, path: Path) -> bool:
        if not path.exists() or not path.is_file():
            return False
        size = path.stat().st_size
        if size > 0:
            with path.open("r+b") as fh:
                fh.write(b"\x00" * size)
                fh.flush()
                os.fsync(fh.fileno())
        path.unlink()
        return True
