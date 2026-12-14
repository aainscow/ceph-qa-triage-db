# The library

What qa_triage has learned about Ceph teuthology failures, shared by everyone who
uses it: `problems/` (a record for each known problem, named after its tracker
issue, or the pull request that fixed it, in a folder for the suite most of its
example jobs ran: `problems/rados/`, `problems/fs/`, ...), `nodes/` (the tree of questions, one
Python file for each node, from the root's, `root.py`, down), `labels/` (jobs whose answer someone settled,
which every change is checked against), `paths/` (where the tree took each settled
job and each example, and with which code of the tree, so that a change is checked
against the jobs it could reach without walking them all), `memory/` (what people answered for each kind of
failure) and `scripts/` (scripts people wrote to pull debug data out of a job's
logs).

The library's index is a web site of every record, published with GitHub Pages: its
home page has a card for each suite whose runs the records were seen in (rados, fs,
rbd, ...), and a box to search every record (by tracker or PR number, words of its
title or notes, daemon, tree path or job); each card leads to the suite's page, which
lists its records by kind and by their place in the tree. A workflow makes it again whenever the records on
main change. `qa_triage index` makes the same site on your own machine, in the
cache, for a browser to open.

qa_triage, in the directory above, uses this library by default: see
[The shared library](../docs/design.md#the-shared-library).
