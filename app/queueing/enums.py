from enum import StrEnum, IntEnum
class JobStatus(StrEnum): pending="pending"; running="running"; completed="completed"; failed="failed"; retry_wait="retry_wait"; cancelled="cancelled"
class JobPriority(IntEnum): low=25; normal=50; high=75; critical=100
ALLOWED={JobStatus.pending:{JobStatus.running,JobStatus.cancelled},JobStatus.running:{JobStatus.completed,JobStatus.retry_wait,JobStatus.failed,JobStatus.cancelled},JobStatus.retry_wait:{JobStatus.pending,JobStatus.cancelled},JobStatus.failed:{JobStatus.pending},JobStatus.completed:set(),JobStatus.cancelled:set()}
def transition(current,target):
 if target not in ALLOWED[JobStatus(current)]:raise ValueError(f"Invalid job transition: {current} -> {target}")
