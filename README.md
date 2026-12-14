# The upstream DB

> **Preview, not in use.** This is what the upstream DB of qa_triage and bug_scrub will
> hold once the tools are split from their data, as the core's
> [docs/repositories.md](https://github.com/aainscow/ceph-qa-triage/blob/main/docs/repositories.md)
> plans. `library/` is a copy of qa_triage's tree and records as they were on
> 2026-12-14 (aainscow/qa-triage d753ffb); `bug_scrub_library/` comes at the swap. Until
> then the tools learn into the repository they use now, which then becomes this DB.
> Comments are welcome as issues on
> [the core](https://github.com/aainscow/ceph-qa-triage/issues).


The records, the decision trees and the settings that qa_triage and bug_scrub use for
Ceph's teuthology runs and its issues on tracker.ceph.com. The tools themselves, the
core, are in [aainscow/ceph-qa-triage](https://github.com/aainscow/ceph-qa-triage); this
repository is only what they know.

```
qa-triage-db.yaml     the configuration: the core it runs with, the tracker, the runs,
                      the scrub's lists, the AI agents that are the default
library/              qa_triage's tree (nodes/), records (problems/), labels/, memory/,
                      paths/ and scripts/
bug_scrub_library/    bug_scrub's tree (nodes/) and the snapshots its nodes cite
qa_triage.sh          run qa_triage with this DB (it fetches the core the first time)
bug_scrub.sh          run bug_scrub with this DB
```

## Running

Clone this repository and run a launcher from it:

```
$ ./qa_triage.sh https://pulpito.ceph.com/<run>/
$ ./bug_scrub.sh run
```

The launcher clones the core (into `~/.cache/qa_triage/core`) the first time, updates it
quietly on each run, and runs it with this directory as the DB. Lessons the tools learn
are pushed to this repository, or proposed as pull requests.

What each key of `qa-triage-db.yaml` means is in the core's
[docs/db.md](https://github.com/aainscow/ceph-qa-triage/blob/main/docs/db.md).

## Checks

A push or pull request is checked with the core the config names (`qa_triage db check`).
A pull request from an owner, member or collaborator that changes only records, settled
jobs or memory is merged once the check passes; any other waits for a person.
