from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from tastearr.runner import refresh_job

JOB_ID = "weekly-refresh"

# The process-wide scheduler, set by start(); None under pytest / before startup.
_scheduler: BackgroundScheduler | None = None


def cron_error(cron: str) -> str | None:
    """Why `cron` isn't a usable crontab expression, or None. Empty = disabled."""
    if not cron.strip():
        return None
    try:
        CronTrigger.from_crontab(cron)
    except ValueError as e:
        return str(e)
    return None


def apply_cron(sched: BackgroundScheduler, cron: str) -> None:
    """Point the refresh job at `cron`; an empty cron removes it."""
    # Remove-then-add rather than replace_existing: before start() APScheduler
    # keeps jobs in a pending list where replace_existing doesn't dedupe.
    if sched.get_job(JOB_ID):
        sched.remove_job(JOB_ID)
    if cron.strip():
        sched.add_job(refresh_job, CronTrigger.from_crontab(cron), id=JOB_ID)


def build_scheduler(cron: str) -> BackgroundScheduler:
    sched = BackgroundScheduler()
    apply_cron(sched, cron)
    return sched


def start(cron: str) -> None:
    # Always started, even with no job, so a cron set later from Settings
    # takes effect without a restart.
    global _scheduler
    _scheduler = build_scheduler(cron)
    _scheduler.start()


def reschedule(cron: str) -> None:
    if _scheduler is not None:
        apply_cron(_scheduler, cron)


def shutdown() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
