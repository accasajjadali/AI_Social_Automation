from dataclasses import dataclass
@dataclass(frozen=True)
class WorkerContext: worker_id:str; services:object
