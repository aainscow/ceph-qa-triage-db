# Adding and changing records and the tree

Anyone can add a record, whether a person or an AI agent working for one. Every record is
checked the same way, against real jobs, before it is merged. This repository holds only
data: a change to the tools themselves is a pull request to the core,
[aainscow/ceph-qa-triage](https://github.com/aainscow/ceph-qa-triage).

## A record

One YAML file per known problem in `library/problems/<suite>/`, named
`<id>-<short-name>.yaml`, where the suite is the one most of its example jobs ran (rados,
fs, rbd, ...). Run `qa_triage lint` (or `./qa_triage.sh lint`) to check it, and
`./qa_triage.sh lint --tidy` to move a record to the folder it belongs in. The core's
CONTRIBUTING.md says how to write one.

## The tree

`library/nodes/` is qa_triage's tree, one file per node, and `bug_scrub_library/nodes/`
is bug_scrub's, each node with the examples it was written for (and, for bug_scrub, a
snapshot of each in `bug_scrub_library/snapshots/`). `./qa_triage.sh verify` and
`./bug_scrub.sh verify` check every example. A change to a node or a script runs on
everyone's machine, so it waits for a person's review.

## Checking before you push

```
$ ./qa_triage.sh db check .
```

checks the configuration, the records, the nodes and bug_scrub's examples; CI runs the
same.
