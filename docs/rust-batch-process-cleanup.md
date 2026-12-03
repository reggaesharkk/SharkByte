# Rust batch process-cleanup decision

This is the experimental SBB2 launcher only. SBQ1 and the historical
Gate 4c strict-containment **FAIL** are unchanged. Use a trusted pinned
executable. Cleanup supervision is not a security sandbox.

| Decision | Scope |
| --- | --- |
| **PASS, scoped POSIX control** | The Linux smoke fixtures verify that an ordinary grandchild stops both after normal direct-worker exit and after a timed-out/refused run, and that the direct child is reaped. The launcher starts a new session, observes the worker exit without reaping it, signals the still-owned process group, then reaps the worker. Keeping the leader alive or waitable until group signaling avoids targeting a reused PID/PGID under the launcher’s sole-waiter contract. Grandchildren are not reaped by this Python process. |
| **Windows control, see hosted test results** | Uses a non-inheritable Job Object handle with kill-on-close, enforces job assignment before sending any request bytes, and explicitly terminates the job and queries its active process count on cleanup. An unavailable or incompatible Job Object is a refusal, not a direct-child-only fallback. The same normal-exit and timeout fixtures check an ordinary descendant in CI. |
| **OPEN** | Windows process creation and Job assignment are not atomic. The trusted executable starts before assignment, with an empty stdin pipe; loader or startup activity in that interval is not contained. POSIX processes deliberately leaving the group, and Windows work created through mechanisms outside the Job, are not covered. Platform process APIs and all filesystem I/O are not inherently wall-clock interruptible. |
| **UNSUPPORTED** | The experimental launcher refuses platforms missing the required process APIs. No memory, CPU, permissions, network, or general untrusted-code isolation is claimed. |

The host checks an explicit response deadline separately; the launcher allows
up to one additional second for direct-worker cleanup confirmation (also
checking active Job membership on Windows). Job assignment failures attempt
to kill and reap the direct worker and return an error. On POSIX the caller
must use `finish_worker` rather than `Popen.wait`, `poll`, or `communicate`
before the context closes. On both platforms the parent owns the bounded
stdout reader; descendants outside this cleanup scope could retain pipe
handles.

References: [Python process wait APIs](https://docs.python.org/3/library/os.html#os.waitid)
and [Microsoft Job Object membership and cleanup](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects).
