from tastearr.scheduler import build_scheduler


def test_build_scheduler_registers_job():
    sched = build_scheduler("0 6 * * 1")
    jobs = sched.get_jobs()
    assert len(jobs) == 1


def test_apply_cron_replaces_and_removes_job():
    from tastearr.scheduler import apply_cron, JOB_ID
    sched = build_scheduler("0 6 * * 1")
    apply_cron(sched, "30 2 * * *")
    jobs = sched.get_jobs()
    assert len(jobs) == 1 and "hour='2'" in str(jobs[0].trigger)
    apply_cron(sched, "")
    assert sched.get_job(JOB_ID) is None


def test_cron_error():
    from tastearr.scheduler import cron_error
    assert cron_error("0 6 * * 1") is None
    assert cron_error("") is None
    assert cron_error("not a cron") is not None
    assert cron_error("99 6 * * 1") is not None
