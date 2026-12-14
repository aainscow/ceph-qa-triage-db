import re

from qa_triage.tree.common import (NOT_FUNCTION, RUNTIME_FRAMES, TOP, at, cores, daemon_logs,
                                   failure, frame_name)
from qa_triage.tree.core import done, node, unknown, when

# Jobs it was written or checked for, with the path each takes.
EXAMPLES = {
    'jenkins-build-2026-08-03_06:06:52-crimson-rados-umbrella-distro-default-trial/423414': 'crash/signal/no-backtrace/fixed-kv-btree-key-mismatch',
    'jjperez-2026-10-19_08:56:15-crimson-rados-wip-perezjos-crimson-only-15-10-2026-PR71760-distro-debug-trial/657442': 'crash/signal/no-backtrace/iohandler-send-segfault',
    # osd.13, the first OSD the watchdog reported dead, aborted on the pipeline's
    # wrong-core assert at 04:13:26, before the thrasher failed and the watchdog barked at
    # 04:15:13; teuthology names osd.12's core first, which hit the same assert only while
    # it was being stopped after the bark.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844680': 'crash/signal/no-backtrace/crimson-pipeline-wrong-core',
    # osd.13, whose core teuthology names, faulted with SIGSEGV on shard 2 at 08:06:08,605,
    # just after its local EC sub-read of two extents of trial18030525-30 had read the first
    # one and then garbage extents (off=105690558929680 size=0); osd.0, 12, 8, 1 and 5 faulted
    # the same way within 30 ms, and the watchdog barked at 08:11:22 (tracker 84439).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845201': 'crash/signal/no-backtrace/crimson-ec-sub-read-garbage-extents',
    # osd.6, whose core teuthology names, faulted with SIGSEGV on shard 0 at 05:14:42,980,
    # and osd.8, which the bark names, 1 ms before it: each just after SnapMapper's add_oid
    # logged the clone it was recovering from a push (on osd.6, 3:c5a0d130:::trial03333983-38:2)
    # with a garbled name ( 2%00%00%10`%00%0033983-38) and a heap address for a snap. The
    # watchdog reported both failed at 05:14:50 and barked at 05:19:55 (tracker 84440).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844843': 'crash/signal/no-backtrace/crimson-clone-push-snap-mapper-garbled-oid',
    # 30 s after the zone thrasher killed zone1, osd.9, 13, 14 and 15 of zone2 aborted at
    # 08:52:49 on mini_flat_map's range_check, each just after its ECBackend::
    # handle_rep_read_reply took a reply from absolute shard 4 (osd.9: PG 3.cs4, acting
    # [NONE,NONE,NONE,NONE,9,8,13,10], from=9(4)); the watchdog reported them at 08:53:00 and
    # barked at 08:58:01 (tracker 84448). teuthology names only osd.12's core, which died
    # later, at 08:54:54, on a recovery assert after zone1 was revived.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845299': 'crash/signal/no-backtrace/crimson-ec-read-reply-range-check',
    # osd.1, the first OSD the watchdog reported dead (04:18:06) and the one it barked about
    # (04:23:07), faulted with SIGSEGV on shard 0 at 04:17:58,789 in
    # crimson::mon::Connection::handle_auth_reply_more < Client::handle_auth_reply_more, while
    # mon.b, out of its zone in stretch mode, reset its session every millisecond and its hunt
    # restarted each time. teuthology names only later cores (osd.3's SIGABRT at 04:22:11), so
    # the tree came here rather than to crash/client/unexplained (tracker 84453).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844693': 'crash/signal/no-backtrace/crimson-mon-client-auth-segv',
    # osd.9, shard 1.5s1 of PG 1.5 (primary osd.10) and the only OSD the daemon watchdog
    # reported dead (08:29:52) before its bark at 08:33:56, had aborted at 08:29:39 on
    # ceph_assert(e.version > info.last_update) in PeeringState::add_log_entry: its messenger
    # had received osd.10's sub-write for 35'228 (#237) before the one for 35'227 (#238), the
    # order osd.10 sent them in (tracker 84447). teuthology names osd.8's core, a SIGSEGV in
    # ECExtentCache::LRU::discard < PG::~PG while the bark was stopping it.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845254': 'crash/signal/no-backtrace/crimson-ec-sub-write-out-of-order',
    # osd.0, the first to die of the OSDs the daemon watchdog first reported dead (04:36:32:
    # osd.0, 12, 3 and 11), aborted at 04:36:23,209 on interval_map::insert's ceph_assert(len ==
    # s.length(v)) in ECCommon::ReadPipeline::complete_read_op, as it completed a client's
    # [read 0~1] of trial07930764-23, a 9306-byte object, that crimson's ECBackend::_read had
    # rounded up to to_read 0,32768,0 (16 KiB of each shard, of which shard 0 held 12 KiB);
    # osd.12 aborted the same way 1 ms later (tracker 84449). teuthology names only osd.10's
    # core, which the watchdog reported dead at 04:36:59; it barked at 04:41:33.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844747': 'crash/signal/no-backtrace/crimson-ec-read-past-object-end',
    # The same failure in the same run, which tracker 84449 lists (osd.13's own log): the
    # check placed it here when it was added for 844747, by the first OSD of the watchdog's
    # first report to die, on the interval_map assert just after a short EC read. Its files
    # were not read for it beyond that.
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844926': 'crash/signal/no-backtrace/crimson-ec-read-past-object-end',
    # osd_type/crimson rados/thrash-erasure-code: the OSDThrasher killed osd.7 at 04:33:46
    # and ran the classic ceph-objectstore-tool --op list-pgs on its store; the tool could not
    # read the crimson OSD's superblock (04:33:48), kill_osd raised, and the daemon watchdog
    # barked at 04:33:49 and killed every daemon. osd.6 and osd.13 faulted with SIGSEGV only
    # at 04:33:56, as they were stopped (cores 1797050037.*, 04:33:57 UTC), and rados bench
    # waited 4800 s for nothing (trackers 84452 and 84441).
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844730': 'crash/signal/no-backtrace/crimson-classic-objectstore-tool',
}

# The daemon watchdog's report of a daemon that died by itself (the first one is of the
# first daemon that died), and its bark, after which it kills every daemon still running.
WATCHDOG_FAILED = r'daemon_watchdog:daemon (\S+) is failed for ~\d+s'
OSD_NAME = r'^([\w-]+)\.osd\.(\d+)$'
BARK = r'daemon_watchdog:BARK! unmounting mounts and killing all daemons'
# A crimson OSD's abort on its pipeline stage's core (tracker 74203), as only its own log
# has it: the C assert's line, "ceph-osd: ./src/crimson/common/operation.h:N: ...
# crimson::PipelineHandle::enter_maybe_sync(...) [with OpT = crimson::osd::RemotePeeringEvent;
# T = crimson::osd::ConnectionPipeline::AwaitActive; ...]: Assertion `stage.core ==
# seastar::this_shard_id()' failed.", whose expression other shards' writes may push to one
# of the next lines; then, where the log has it, the crash handler's "ERROR 2026-12-12
# 04:13:26,882 [shard 2:main] osd - Aborting Got SIGABRT on shard 2 - Stopping all shards".
PIPELINE_FUNCTION = r'operation\.h:\d+: .*PipelineHandle::enter_maybe_sync\('
PIPELINE_ASSERT = r"Assertion `stage\.core == seastar::this_shard_id\(\)' failed"
OP_OF = re.compile(r'OpT = crimson::osd::(\w+); T = crimson::osd::(\w+::\w+)')
ABORTED = re.compile(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \[shard \d+:\w+\] osd - '
                     r'Aborting Got SIGABRT on shard \d+')
# When a line was logged: a crimson OSD's log line, and teuthology.log's.
OSD_TIME = re.compile(r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+ \[shard \d+:')
LOG_TIME = re.compile(r'^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)')

# A crimson OSD's EC sub-read that walks a freed copy of its extent list (tracker 84439).
# ECBackend::handle_rep_read_op takes each object's entry of the sub-read by value and walks
# the extent list inside that copy, which is freed once the first extent's store read
# suspends. It then hands maybe_chunked_read extents read from freed memory: offsets that are
# heap addresses, with size 0 ("ECBackend::maybe_chunked_read: tid=144115188075855933
# hoid=3:dcd2ade2:::trial18030525-30:head off=105690558929680 size=0 flags=32", where
# 105690558929680 is 0x602000389b10). The OSD faults on that shard a few hundred lines later
# ("ERROR 2026-12-12 08:06:08,605 [shard 2:main] osd - Aborting Got SIGSEGV on shard 2 -
# Stopping all shards"). Its printed backtrace names only the nearest exported symbols, which
# vary by build (ECBackend::objects_read_and_reconstruct, Heartbeat::Peer::do_send_heartbeat,
# ECBackend::_read), so the garbage reads are what tell it. No object in a test is a TB
# (10^12) long, and a user-space address is below 2^47 (15 digits).
SEGV = re.compile(r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+ \[shard (\d+):\w+\] osd - '
                  r'(?:Aborting )?Got SIGSEGV on shard \d+')
GARBAGE_READ = re.compile(r'\[shard (\d+):\w+\] osd - .*ECBackend::maybe_chunked_read: '
                          r'tid=(\d+) hoid=(\S+) off=([1-9]\d{12,14}) size=0 ')
TO_READ = re.compile(r'to_read=\{\S+: (\[[^\]]*\])\}')
# At most how many lines of the OSD's log its first garbage read comes before its fault.
GARBAGE_BEFORE = 5000

# A crimson EC primary's abort on a sub-read reply from a shard of a pool's second zone
# (tracker 84448). In a pool over two zones (num_zones=2) crimson's
# ECBackend::handle_rep_read_reply files a reply under its absolute shard (k+m or more for
# the second zone), where the shared ECCommon read pipeline's shard_extent_map_t keys its
# mini_flat_map by relative shard (0..k+m-1), whose range check then fails. Only the OSD's
# own log has it: "DEBUG 2026-12-12 08:52:49,506 [shard 1:main] osd -  pg_epoch 68
# pg[3.cs4( ... sis=67) [NONE,NONE,NONE,NONE,9,8,13,10]p9(4) r=4 ... ECBackend::
# handle_rep_read_reply: from=9(4) reply=ECSubReadReply(...", a few lines later on the same
# shard "ERROR 2026-12-12 08:52:49,506 [shard 1:main] osd - .../src/common/mini_flat_map.h:46
# : In function 'void mini_flat_map<KeyT, ValueT, IntT>::range_check(KeyT) const [with KeyT =
# shard_id_t; ...]', ceph_assert(0 <= i_s && i_u < max_size())", then "Aborting Got SIGABRT
# on shard 1", and about 150 lines later a backtrace whose frames are " 6#
# ECUtil::shard_extent_map_t::insert_in_shard(...)" and " 7#
# crimson::osd::ECBackend::handle_rep_read_reply(ECSubReadReply&)".
RANGE_CHECK = (r"mini_flat_map\.h:\d+ : In function '[^']*range_check\(KeyT\) const "
               r"\[with KeyT = shard_id_t;.*ceph_assert\(0 <= i_s && i_u < max_size\(\)\)")
READ_REPLY = re.compile(r'\[shard (\d+):\w+\] osd - .*ECBackend::handle_rep_read_reply: '
                        r'from=(\d+\(\d+\))')
PG_ACTING = re.compile(r'pg\[([\w.]+)\(.*?\) (\[[\w,]*\])p\d+\(\d+\)')
REPLY_FRAME = re.compile(r'\d+# crimson::osd::ECBackend::handle_rep_read_reply\(')
INSERT_FRAME = re.compile(r'\d+# ECUtil::shard_extent_map_t::insert_in_shard\(')
OSD_SHARD = re.compile(r'\[shard (\d+):\w+\] osd - ')
# How many lines of the OSD's log before its assert the reply may be, and after it its
# backtrace (the crash handler prints it about 150 lines later).
REPLY_BEFORE, BACKTRACE_AFTER = 20, 300
# At most how many OSDs of the watchdog's first report are read.
FIRST_REPORT_MOST = 8

# A crimson OSD's fault in its mon client's auth handshake with a monitor (tracker 84453).
# crimson::mon::Client looks its pending mon connections up by the monitor's address. A hunt
# restart ("monc - reopen_session to mon.-1" after "monc - active conn reset
# v2:10.20.193.94:3300/0", or "monc - operator() continuing the hunt" from its tick) closes
# them and opens new ones to the same monitors, whose auth is null until their own handshake
# sets it up; the closed connection's next auth step then reaches the new one: "ERROR
# 2026-12-12 04:17:58,789 [shard 0:main] osd - Aborting Got SIGSEGV on shard 0 - Stopping all
# shards", then "  0# crimson::mon::Connection::handle_auth_reply_more[abi:cxx11](ceph::
# buffer::v15_2_0::list const&) in ceph-osd" and " 1# crimson::mon::Client::
# handle_auth_reply_more(...) in ceph-osd" (or do_auth_single, handle_auth_done). In stretch
# mode a monitor out of the OSD's zone drops its session at once, so the hunt restarts about
# a thousand times a second.
FRAME = re.compile(r'^\s*(\d+)# (.+?) in (\S+)\s*$')
MON_AUTH = re.compile(r'^crimson::mon::\w+::\w*auth\w*$', re.I)
HUNT = re.compile(r'\[shard \d+:\w+\] monc - (?:operator\(\) continuing the hunt|'
                  r'reopen_session to mon\.-1)')
RESET = re.compile(r'\[shard \d+:\w+\] monc - active conn reset (\S+)')
# How many lines of the OSD's log before its fault are read for the hunt, and after it for
# its backtrace; and at most how many seconds the fault comes before the watchdog's report.
HUNT_BEFORE, FRAMES_AFTER, REPORTED_WITHIN = 400, 60, 120

# A crimson EC replica's abort on a sub-write older than the head of its PG shard's log,
# because the primary sent it the sub-writes of two ops out of version order (tracker
# 84447). ECCommon's RMW pipeline hands an op's sub-writes to PG::send_message_osd_cluster,
# which in crimson walks them in a seastar::do_for_each whose future it ignores: the walk can
# yield mid-batch, and the next op's batch can then reach a shard first. The replica applies
# sub-writes in the order they arrive, so the later one sets last_update and the earlier one
# then asserts, just after its append_log on the same reactor ("pg_epoch 35 pg[1.5s1( v
# 35'228 (0'0,35'228] ... PeeringState::append_log append_log log((0'0,35'228],
# crt=35'228) [35'227 (0'0) modify ..."): "ERROR 2026-12-12 08:29:39,115 [shard 2:main] osd -
# /ceph/rpmbuild/BUILD/ceph/src/osd/PeeringState.cc:5291 : In function 'void
# PeeringState::add_log_entry(const pg_log_entry_t&, ObjectStore::Transaction&, bool)',
# ceph_assert(e.version > info.last_update)", with ECBackend::handle_sub_write in its
# backtrace. What shows the cause is the messenger's receipt of the two sub-writes, the newer
# first, on one connection from the primary ("osd.9(cluster) ... >> osd.10 v2:...] <== #237,0
# === MOSDECSubOpWrite(1.5s1 35/33 ECSubWrite(tid=..., reqid=client.4764.0:3775,
# at_version=35'228, ..." and then "<== #238,0 === ... at_version=35'227, ..."). A replica
# that received them in order and applied them out of order, or got one sub-write twice, is
# another bug and is left alone; so is append_log_entries_update_missing's assert, the
# replica-side reorder of tracker 80205.
ADD_LOG_ENTRY = re.compile(r"\[shard (\d+):\w+\] osd - .*In function '[^']*PeeringState::"
                           r"add_log_entry\([^']*', ceph_assert\(e\.version > "
                           r"info\.last_update\)")
APPEND_LOG = re.compile(r"\[shard (\d+):\w+\] osd - +pg_epoch \d+ pg\[(\w+\.\w+s\d+)\( v "
                        r"(\d+'\d+) .*PeeringState::append_log append_log log\(.*?\) "
                        r"\[(\d+'\d+) ")
RECEIVED = re.compile(r'>> (osd\.\d+) \S+\] <== #(\d+),\d+ === MOSDECSubOpWrite\(')
SUB_WRITE_FRAME = r'^\s*\d+# crimson::osd::ECBackend::handle_sub_write\('
# A crimson OSD's crash handler on a fatal signal.
FATAL = r'Got SIG(?:ABRT|SEGV|BUS|FPE|ILL) on shard \d+'
# How many lines of the OSD's log before the assert its append_log may be, and after it
# the crash handler's abort; at most how many lines before it the older sub-write's receipt
# is; and how many lines after it the backtrace's handle_sub_write frame is looked for.
APPEND_BEFORE, ABORT_AFTER, RECEIVED_BEFORE, SUB_WRITE_FRAME_AFTER = 40, 20, 20000, 5000

# A crimson OSD's abort on an EC client read that wanted more of its shards than they hold
# (tracker 84449), as only its own log has it. crimson's PGBackend::read clamps a client's
# extent to the object's size, but ECBackend::_read then rounds it up to whole stripes without
# clipping it at the object's end ("PG::run_executer: object 3:6557b209:::trial07930764-23:head
# handle op read 0~1" on a 9306-byte object, then "get_min_want_to_read_shards: to_read
# 0,32768,0 read_request {0:[0~16384],1:[0~16384]}"). The shard reads stop at the object's
# end, so ECCommon's read pipeline completes the read ("finish_single_request completing
# hoid=3:6557b209:::trial07930764-23:head res=read_result_t(r=0, errors={}, ...", whose
# buffers_read and zeros_for_decode reach 12288 bytes of each shard where its
# shard_want_to_read wants 16384) with buffers shorter than the range it inserts, and a few
# lines later, on the same reactor, aborts: "ERROR 2026-12-12 04:36:23,209 [shard 1:main] osd
# - /ceph/rpmbuild/BUILD/ceph/src/common/interval_map.h:177 : In function 'void
# interval_map<K, V, S, C, nonconst_iterator>::insert(K, K, V&&) [with ...]', ceph_assert(len
# == s.length(v))", then "Aborting Got SIGABRT on shard 1 - Stopping all shards". Its
# backtrace, some 900 lines later, has " 6# ECCommon::ReadPipeline::complete_read_op(
# ECCommon::ReadOp&&) in ceph-osd" and " 7# crimson::osd::ECBackend::handle_rep_read_reply(
# ECSubReadReply&) in ceph-osd". On a degraded PG the same read aborts instead on
# ClientReadCompleter::finish_single_request's ceph_assert(r == 0), which other causes reach
# too (tracker 84450), so that assert is not taken here. crash/client/unexplained asks the
# same where teuthology names no core.
NEWLY_FAILED = r'daemon_watchdog:daemon (\S+) is failed for ~(\d+)s'
RUN_ON = r'teuthology\.orchestra\.run\.([\w.-]+):> '
INTERVAL_LITERAL = 'ceph_assert(len == s.length(v))'
INTERVAL_ASSERT = (r"interval_map\.h:\d+ : In function '[^']*interval_map<[^']*>::insert\("
                   r".*', ceph_assert\(len == s\.length\(v\)\)")
READ_COMPLETING = r'finish_single_request completing hoid=(\S+) res=read_result_t\(r=0\b'
# What the read holds of each shard (buffers_read's maps: '0:{0~12288(12288)}'), and what it
# wants of each and pads with zeros ('0:[0~16384],1:[0~16384]', '1:[0~12288]').
SHARDS_READ = r'buffers_read=shard_extent_map: \(.*?maps=\{(.*?)\}\), processed_read_requests='
SHARDS_WANTED = r'shard_want_to_read=\{(.*?)\}, zeros_for_decode=\{(.*?)\}'
READ_EXTENTS = r'(\d+):\{([^}]*)\}'
WANT_EXTENTS = r'(\d+):\[([^\]]*)\]'
EXTENT = r'(\d+)~(\d+)'
# The PG a crimson OSD's line is about, as in 'pg[3.6s0('; when it logged a line, to the
# millisecond; and its crash handler's first line on a fatal signal, whatever killed it.
PG_OF = r'\bpg\[(\w+\.\w+)\('
OSD_STAMP = r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),(\d+) '
OSD_CRASHED = (r'\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),(\d+) (?:\[shard \d+:\w+\] )?osd - '
               r'(?:Aborting )?Got SIG(?:ABRT|SEGV|BUS|FPE|ILL) on shard')
# The frames of the backtrace the crash handler logs after the assert.
READ_FRAME = (r'^\s*\d+# (ECCommon::ReadPipeline::complete_read_op|'
              r'crimson::osd::ECBackend::handle_rep_read_reply)\(')
# At most how many lines before the assert its read's completion is, after it the crash
# handler's line is, and after it the backtrace's frames are (some 900 for osd.0 of 844747).
COMPLETION_BEFORE, INSERT_ABORT_AFTER, READ_FRAMES_AFTER = 8, 8, 3000

# The OSDThrasher's kill_osd (qa/tasks/ceph_manager.py), with thrashosds'
# ceph_objectstore_tool on (the default), runs the classic ceph-objectstore-tool on the store
# of the OSD it has just stopped, --op list-pgs first ("ceph-objectstore-tool --err-to-stderr
# --no-mon-config ... --data-path /var/lib/ceph/osd/ceph-7 ... --op list-pgs"), and raises if
# it fails. The classic tool reads the OSD superblock with snap 0 ("read meta
# #-1:7b3f43c4:::osd_superblock:0# 0x0~0 = -2"), and a crimson OSD writes it with
# CEPH_NOSNAP, so on a crimson OSD, whatever its store, it says "Failure to read OSD
# superblock: (2) No such file or directory" and exits 1 (trackers 84452 and 84441).
# kill_osd raises "Exception: ceph-objectstore-tool: exp list-pgs failure with status 1",
# the daemon watchdog logs "OSDThrasher failed", barks and kills every daemon. Crimson OSDs
# may fault as they stop (osd.6's own log: "Aborting Got SIGSEGV on shard 0", 7 s after the
# bark, in 844730), and teuthology then finds their cores, which brings the job here,
# although it had begun to fail before any of them crashed.
TOOL_RUN = (RUN_ON + r'.*\bceph-objectstore-tool --err-to-stderr .*--data-path '
            r'/var/lib/ceph/osd/([\w-]+)-(\d+) .*--op (\S+)')
TOOL_RAISED = r'(?:^|:)Exception: ceph-objectstore-tool: (.+?) failure with status (\d+)'
NO_SUPERBLOCK = (r'teuthology\.orchestra\.run\.([\w.-]+)\.stderr:'
                 r'Failure to read OSD superblock: (.+)$')
SUPERBLOCK_READ = r'read meta (#-1:\w+:::osd_superblock:0#) \S+ = (-\d+)$'
KILLED = r'tasks\.thrashosds\.thrasher:Killing osd (\d+), '
THRASHER_FAILED = r'daemon_watchdog:OSDThrasher failed'
# teuthology's look at a core file, by its name: the core pattern it sets, %t.%p.core, says
# when the core was dumped, in seconds since 1970 (UTC). A core dumped more than CORE_SLACK
# seconds before the thrasher stopped the OSD the tool read is of a crash that came first.
CORE_FILE = r'core looks like: \S*/remote/([\w-]+)/coredump/(\d{9,11})\.\d+\.core'
CORE_SLACK = 10


def stamp(pattern, hit):
    """When hit was logged, by pattern, as 'YYYY-MM-DD HH:MM:SS', which sorts as time
    does; '' if it does not say."""
    found = pattern.search(hit.text) if hit else None
    return f'{found.group(1)} {found.group(2)}' if found else ''


def seconds(time):
    """time, as stamp gives it, in seconds since a fixed day; None if it is not one."""
    found = re.match(r'(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)$', time or '')
    if not found:
        return None
    year, month, day, hour, minute, second = [int(n) for n in found.groups()]
    # Days by the civil calendar, from a year that starts in March.
    if month <= 2:
        year -= 1
    era = year // 400
    of_era = year - era * 400
    of_year = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    days = era * 146097 + of_era * 365 + of_era // 4 - of_era // 100 + of_year
    return ((days * 24 + hour) * 60 + minute) * 60 + second


def failed_at(ctx):
    """(line, time) where the job failed: the first of the failure reason's line, the
    first task failure's and the watchdog's bark, and its time, or that of the last line
    before it that has one; (None, '') if there is none."""
    ends = [h for h in (failure(ctx), ctx.first('task_failed')) if h]
    ends += ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts', max_hits=1)
    if not ends:
        return None, ''
    end = min(ends, key=lambda h: h.line)
    time = stamp(LOG_TIME, end)
    if not time:
        timed = [h for h in ctx.between(max(1, end.line - 30), end.line, 'teuthology.log')
                 if stamp(LOG_TIME, h)]
        time = stamp(LOG_TIME, timed[-1]) if timed else ''
    return end, time


def crimson_pipeline_wrong_core(ctx):
    """done if a crimson OSD aborted, in its own log, on the pipeline's stage.core ==
    this_shard_id() assert in enter_maybe_sync at ConnectionPipeline::AwaitActive before the
    job failed: the first OSD the daemon watchdog reported dead before then, or, if it
    reported none, the OSD whose core the tree followed. None otherwise, such as when the
    abort came only after the failure, while the OSDs were being stopped."""
    end, end_time = failed_at(ctx)
    if not end_time:
        return None
    reported = [h for h in ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~',
                                      max_hits=1) if h.line < end.line]
    followed = ctx.facts.get('daemon', '')
    if reported:
        who = re.search(WATCHDOG_FAILED, reported[0].text).group(1)
    else:
        who = f'ceph.{followed}'
    name = re.match(OSD_NAME, who)
    if not name:
        return None
    cluster, osd = name.groups()
    for log in (f'remote/*/log/{cluster}-osd.{osd}.log.gz',
                f'remote/*/log/*/{cluster}-osd.{osd}.log.gz'):
        function = ctx.search(log, PIPELINE_FUNCTION, 'PipelineHandle::enter_maybe_sync(',
                              max_hits=1)
        if not function:
            continue
        crashed = function[0]
        asserted = ctx.search(crashed.file, PIPELINE_ASSERT,
                              'stage.core == seastar::this_shard_id()', max_hits=1)
        if not asserted or not 0 <= asserted[0].line - crashed.line <= 3:
            return None
        if 'AwaitActive' not in crashed.text + asserted[0].text:
            return None
        # When it aborted: the crash handler's line just after the assert, or else the last
        # line before the assert that says when it was logged.
        window = ctx.between(max(1, crashed.line - 20), crashed.line + 60, crashed.file)
        aborted = [h for h in window if h.line > crashed.line and ABORTED.search(h.text)]
        timed = [h for h in window if h.line < crashed.line and OSD_TIME.search(h.text)]
        shown = aborted[0] if aborted else (timed[-1] if timed else None)
        time = stamp(OSD_TIME, shown)
        if not time or not time < end_time:
            return None
        op = OP_OF.search(crashed.text)
        what = f'a {op.group(1)}' if op else 'an op'
        if reported:
            first = f'osd.{osd}, the first OSD the daemon watchdog reported dead{at(reported[0])},'
        else:
            first = f'osd.{osd}, whose core teuthology names,'
        other = followed if reported and followed and followed != f'osd.{osd}' else ''
        core = next((h for program, daemon, h in cores(ctx) if daemon == followed), None)
        lines = reported[:1] + [crashed]
        if asserted[0].line != crashed.line:
            lines.append(asserted[0])
        lines += [shown, end] + ([core] if core else [])
        sentence = (f'{first} had aborted in its own log at {time[11:]}, before the job '
                    f'failed at {end_time[11:]}, on the assertion stage.core == '
                    'seastar::this_shard_id() in crimson::PipelineHandle::enter_maybe_sync '
                    f'(src/crimson/common/operation.h): {what} entered '
                    'ConnectionPipeline::AwaitActive on another shard than its stage. A '
                    'crimson OSD writes its crash only to its own log, so teuthology.log '
                    'shows only the watchdog reports and the core files')
        if other:
            sentence += (f'; teuthology names the core of {other} first, but the watchdog '
                         f'reported osd.{osd} dead first')
        return done('crimson-pipeline-wrong-core', sentence, *lines,
                    key='crimson OSD abort: enter_maybe_sync stage.core != this_shard_id()',
                    daemon=f'osd.{osd}', daemon_type='osd', cluster=cluster,
                    assert_function='PipelineHandle::enter_maybe_sync',
                    assertion='stage.core == seastar::this_shard_id()',
                    source='crimson/common/operation.h',
                    stage='ConnectionPipeline::AwaitActive', log=crashed.file,
                    **({'op': op.group(1)} if op else {}))
    return None


def crimson_ec_sub_read_garbage(ctx, who, faulted):
    """done if who, a crimson OSD whose core the tree followed, faulted with SIGSEGV before
    the job failed, and its own log shows, shortly before and on the same shard,
    ECBackend::maybe_chunked_read called with a garbage extent (an offset that is a heap
    address, size 0): its handle_rep_read_op walked a freed copy of a sub-read's extent list
    (tracker 84439). faulted is the first line of who's log with its SIGSEGV, or None. None
    otherwise."""
    if not faulted:
        return None
    if not SEGV.search(faulted.text):
        found = ctx.search(faulted.file, SEGV.pattern, 'Got SIGSEGV on shard', max_hits=1)
        if not found:
            return None
        faulted = found[0]
    shard = SEGV.search(faulted.text).group(3)
    time = stamp(SEGV, faulted)
    end, end_time = failed_at(ctx)
    if end_time and not time < end_time:
        return None
    garbage = ctx.search(faulted.file, GARBAGE_READ.pattern, 'size=0 flags=', max_hits=1)
    read = GARBAGE_READ.search(garbage[0].text) if garbage else None
    if not read or read.group(1) != shard or \
            not 0 < faulted.line - garbage[0].line <= GARBAGE_BEFORE:
        return None
    tid, hoid, off = read.group(2), read.group(3), read.group(4)
    asked = [h for h in ctx.search(faulted.file,
                                   rf'ECBackend::handle_rep_read_op: tid={tid} to_read=',
                                   f'handle_rep_read_op: tid={tid} to_read=', max_hits=1)
             if h.line < garbage[0].line]
    extents = TO_READ.search(asked[0].text) if asked else None
    core = next((h for program, daemon, h in cores(ctx) if daemon == who), None)
    asked_for = f', which asked for the extents {extents.group(1)},' if extents else ''
    before = f', before the job failed at {end_time[11:]}' if end_time else ''
    sentence = (f'{who} faulted with SIGSEGV on shard {shard} at {time[11:]}{before}. Just '
                f'before, on that shard, its EC sub-read (tid {tid}) of {hoid}{asked_for} '
                f'was passing ECBackend::maybe_chunked_read garbage extents such as '
                f'off={off} size=0, an offset that is a heap address: '
                'ECBackend::handle_rep_read_op walks a freed copy of the sub-read\'s extent '
                'list. A crimson OSD writes its crash only to its own log, so teuthology.log '
                'shows only the watchdog\'s reports and the core files')
    lines = asked[:1] + [garbage[0], faulted] + ([end] if end else []) + \
        ([core] if core else [])
    return done('crimson-ec-sub-read-garbage-extents', sentence, *lines,
                key='crimson OSD SIGSEGV after maybe_chunked_read of garbage extents in '
                    'ECBackend::handle_rep_read_op',
                daemon=who, daemon_type='osd', function='ECBackend::handle_rep_read_op',
                read_function='ECBackend::maybe_chunked_read', log=faulted.file, shard=shard)


def snap_mapper_freed(ctx, who, end, end_time):
    """done if who, a crimson OSD, faulted with SIGSEGV before the job failed (end and
    end_time as failed_at gives them), and its own log shows, shortly before and on the same
    shard, PGRecovery::on_local_recover of a pushed clone and then SnapMapper's add_oid or
    set_snaps logging that clone with a garbled name (NUL bytes, %00) or snaps (heap
    addresses): it read the push's freed ObjectRecoveryInfo (tracker 84440). None
    otherwise."""
    # ECCommon::RecoveryBackend::handle_recovery_push calls PG::on_local_recover, which
    # drops the future of PGRecovery::on_local_recover. That runs in a seastar thread and
    # holds the push's ObjectRecoveryInfo and transaction by reference. For a clone,
    # SnapMapper's remove_oid reads the store and the thread yields; the push is committed
    # and its message freed meanwhile, and add_oid then reads the freed recovery_info.
    # remove_oid, which got the object by value, logs its right name ("snap_mapper
    # [pg_id:1, ...] remove_oid 3:843bc543:::trial03333983-30:b"); add_oid and set_snaps log
    # a name whose first bytes are a heap address, which hobject_t escapes as %00, and snaps
    # that are heap addresses ("snap_mapper add_oid 3:843bc543::: 5%00%00%10`%00%0033983-30:b
    # 9,a,601000345b00"). The OSD faults on that shard within about a hundred lines
    # ("Aborting Got SIGSEGV on shard 0 - Stopping all shards"), under SnapMapper::add_oid <
    # set_snaps < clear_snaps, whose frame 0 is mis-symbolized (ECBackend::getxattr,
    # pg_missing_set::rmissing_erase). No object name in a test has a NUL byte, and no snap
    # id in one is 9 hex digits long.
    freed_line = (r'\[shard \d+:\w+\] osd - snap_mapper (?:add_oid|set_snaps) '
                  r'\d+:[0-9a-f]+:.*(?:%00|[ ,][0-9a-f]{9,}(?:,[0-9a-f]+)*\s*$)')
    call_of = re.compile(r'\[shard (\d+):\w+\] osd - snap_mapper (add_oid|set_snaps) '
                         r'(\d+:[0-9a-f]+):(.*):(\w+) (\S*)\s*$')
    # At most how many lines of the OSD's log the garbled line comes before its fault, and
    # the clone's on_local_recover before the garbled line; and in how many lines after the
    # fault its backtrace is looked for.
    most_before, frames_after = 2000, 300
    faults = []
    for log in daemon_logs(who):
        for hit in ctx.search(log, SEGV.pattern, 'Got SIGSEGV on shard', max_hits=4):
            if all(f.file != hit.file for f in faults):
                faults.append(hit)
    for faulted in faults:
        shard = SEGV.search(faulted.text).group(3)
        time = stamp(SEGV, faulted)
        if end_time and not time < end_time:
            continue
        freed = call = None
        for hit in ctx.search(faulted.file, freed_line, 'osd - snap_mapper ', max_hits=5):
            found = call_of.search(hit.text)
            if not found or found.group(1) != shard or (
                    not 0 < faulted.line - hit.line <= most_before):
                continue
            if '%00' in found.group(4) or any(len(s) >= 9 for s in found.group(6).split(',')):
                freed, call = hit, found
                break
        if not freed:
            continue
        pool_hash, snap = call.group(3), call.group(5)
        recovered = [h for h in ctx.search(faulted.file,
                                           rf'\[shard {shard}:\w+\] osd - .*PGRecovery::'
                                           rf'on_local_recover: {re.escape(pool_hash)}:\S*:'
                                           rf'{re.escape(snap)}\s*$',
                                           f'on_local_recover: {pool_hash}:', max_hits=20)
                     if 0 < freed.line - h.line <= most_before]
        if not recovered:
            continue
        recovered = recovered[-1]
        obj = re.search(r'on_local_recover: (\S+)', recovered.text).group(1)
        removed = [h for h in ctx.search(faulted.file,
                                         rf'\[shard {shard}:\w+\] osd - snap_mapper .*\] '
                                         rf'remove_oid {re.escape(obj)}\s*$',
                                         f'remove_oid {obj}', max_hits=20)
                   if recovered.line < h.line < freed.line]
        frames = [h for h in ctx.search(faulted.file, r'\d+# SnapMapper::add_oid\(',
                                        'SnapMapper::add_oid(', max_hits=3)
                  if 0 < h.line - faulted.line <= frames_after]
        core = next((h for program, daemon, h in cores(ctx) if daemon == who), None)
        name, snaps = call.group(4), call.group(6)
        wrong = ['a name with NUL bytes in it (%00)'] if '%00' in name else []
        addresses = [s for s in snaps.split(',') if len(s) >= 9]
        if addresses:
            wrong.append(f'a snap that is a heap address ({addresses[0]})')
        why = ' and '.join(wrong)
        garbled = f'{pool_hash}:{name}:{snap} {snaps}'.rstrip()
        before = f', before the job failed at {end_time[11:]}' if end_time else ''
        read = f', which teuthology read{at(core)}' if core else ''
        sentence = (f'{who} faulted with SIGSEGV on shard {shard} at {time[11:]}{before}, '
                    f'while it recovered the pushed clone {obj}. PGRecovery::on_local_recover '
                    f"logged the clone by its right name, but SnapMapper's {call.group(2)} then "
                    f'logged it as {garbled}, with {why}: it read the '
                    "push's ObjectRecoveryInfo after the push was freed, as "
                    'PG::on_local_recover drops the future of PGRecovery::on_local_recover. A '
                    'crimson OSD writes its crash only to its own log, so teuthology.log shows '
                    f"only the watchdog's reports and the core files{read}")
        lines = [recovered] + removed[-1:] + [freed, faulted] + frames[:1]
        lines += ([end] if end else []) + ([core] if core else [])
        return done('crimson-clone-push-snap-mapper-garbled-oid', sentence, *lines,
                    key='crimson OSD SIGSEGV after SnapMapper add_oid of a pushed clone '
                        'with a garbled name, in PGRecovery::on_local_recover',
                    daemon=who, daemon_type='osd', function='PGRecovery::on_local_recover',
                    snap_mapper_function=f'SnapMapper::{call.group(2)}', log=faulted.file,
                    shard=shard)
    return None


def crimson_clone_push_freed(ctx, who):
    """done if a crimson OSD, the one whose core the tree followed or else the first the
    daemon watchdog reported dead before the job failed, faulted with SIGSEGV while it
    recovered a pushed clone from the freed push, as snap_mapper_freed reads its own log
    (tracker 84440). None otherwise."""
    end, end_time = failed_at(ctx)
    tried = [who] if re.match(r'^osd\.\d+$', who) else []
    reported = [h for h in ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~',
                                      max_hits=1) if not end or h.line < end.line]
    name = None
    if reported:
        name = re.match(OSD_NAME, re.search(WATCHDOG_FAILED, reported[0].text).group(1))
    if name and f'osd.{name.group(2)}' not in tried:
        tried.append(f'osd.{name.group(2)}')
    for osd in tried:
        found = snap_mapper_freed(ctx, osd, end, end_time)
        if found:
            return found
    return None


def first_report(ctx, end):
    """[(daemon, line)] of the daemon watchdog's first report of daemons that died by
    themselves, before end: each daemon it names, in its order, until it names one again
    (its next report); at most FIRST_REPORT_MOST."""
    batch, seen = [], set()
    for hit in ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~', max_hits=32):
        if hit.line >= end.line:
            break
        who = re.search(WATCHDOG_FAILED, hit.text).group(1)
        if who in seen:
            break
        seen.add(who)
        batch.append((who, hit))
    return batch[:FIRST_REPORT_MOST]


def crimson_ec_read_reply_range_check(ctx):
    """done if a crimson OSD of the daemon watchdog's first report of dead daemons (or, if
    it reported none, the OSD whose core the tree followed) aborted, in its own log and
    before the job failed, on mini_flat_map<shard_id_t, ...>::range_check's
    ceph_assert(0 <= i_s && i_u < max_size()), with a ECBackend::handle_rep_read_reply line
    on the same shard just before it or that function's frame in its backtrace: crimson
    filed an EC sub-read reply under its absolute shard, beyond the k+m relative shards the
    read pipeline's map holds (tracker 84448). None otherwise."""
    end, end_time = failed_at(ctx)
    if not end_time:
        return None
    followed = ctx.facts.get('daemon', '')
    batch = first_report(ctx, end) or [(f'ceph.{followed}', None)]
    for who, reported in batch:
        name = re.match(OSD_NAME, who)
        if not name:
            continue
        cluster, osd = name.groups()
        for log in (f'remote/*/log/{cluster}-osd.{osd}.log.gz',
                    f'remote/*/log/*/{cluster}-osd.{osd}.log.gz'):
            asserted = ctx.search(log, RANGE_CHECK, 'range_check(KeyT)', max_hits=1)
            if not asserted:
                continue
            crashed = asserted[0]
            time = stamp(OSD_TIME, crashed)
            shard = OSD_SHARD.search(crashed.text)
            if not time or not time < end_time or not shard:
                break
            window = ctx.between(max(1, crashed.line - REPLY_BEFORE),
                                 crashed.line + BACKTRACE_AFTER, crashed.file)
            replies = [h for h in window if h.line < crashed.line and READ_REPLY.search(h.text)
                       and READ_REPLY.search(h.text).group(1) == shard.group(1)]
            frame = next((h for h in window if h.line > crashed.line and
                          REPLY_FRAME.search(h.text)), None)
            if not replies and not frame:
                break
            inserted = next((h for h in window if h.line > crashed.line and
                             INSERT_FRAME.search(h.text)), None)
            aborted = next((h for h in window if h.line > crashed.line and
                            ABORTED.search(h.text)), None)
            reply = READ_REPLY.search(replies[-1].text) if replies else None
            acting = PG_ACTING.search(replies[-1].text) if replies else None
            if reported:
                first = (f'osd.{osd}, one of the OSDs the daemon watchdog first reported '
                         f'dead{at(reported)},')
            else:
                first = f'osd.{osd}, whose core teuthology names,'
            took = f'a sub-read reply from {reply.group(2)}' if reply else 'a sub-read reply'
            if acting:
                took += f' for PG {acting.group(1)} (acting set {acting.group(2)})'
            other = followed if followed and followed != f'osd.{osd}' else ''
            core = next((h for program, daemon, h in cores(ctx) if daemon == followed), None)
            sentence = (f'{first} had aborted in its own log at {time[11:]}, before the job '
                        f'failed at {end_time[11:]}: crimson\'s '
                        f'ECBackend::handle_rep_read_reply took {took} and failed '
                        'ceph_assert(0 <= i_s && i_u < max_size()) in mini_flat_map::range_check '
                        '(src/common/mini_flat_map.h) as it filed the reply in the EC read '
                        'pipeline\'s per-shard map. In a pool over two zones it files a reply '
                        'under its absolute shard, k+m or more for the second zone, where that '
                        'map holds only the k+m relative shards. A crimson OSD writes its crash '
                        'only to its own log, so teuthology.log shows only the watchdog\'s '
                        'reports and the core files')
            if other:
                sentence += (f'; the core teuthology names is {other}\'s, not that of the '
                             'OSD that died first')
            lines = ([reported] if reported else []) + replies[-1:] + [crashed]
            lines += [h for h in (aborted, inserted, frame) if h] + [end]
            lines += [core] if core else []
            facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
                     'assert_function': 'mini_flat_map::range_check',
                     'assertion': '0 <= i_s && i_u < max_size()',
                     'function': 'ECBackend::handle_rep_read_reply',
                     'source': 'common/mini_flat_map.h', 'log': crashed.file}
            if inserted:
                facts['caller'] = 'ECUtil::shard_extent_map_t::insert_in_shard'
            if reply:
                facts['reply_from'] = reply.group(2)
            if acting:
                facts['pg'] = acting.group(1)
            return done('crimson-ec-read-reply-range-check', sentence, *lines,
                        key='crimson OSD abort: mini_flat_map range_check on an EC sub-read '
                            'reply in ECBackend::handle_rep_read_reply',
                        **facts)
    return None


def crimson_mon_client_auth(ctx, who):
    """done if, in a crimson job, the first OSD the daemon watchdog reported dead before the
    job failed (or, if it reported none, who, the OSD whose core the tree followed) faulted
    with SIGSEGV in its own log shortly before that report (before the job failed), and the
    backtrace after the fault starts (frame 0 to 2) in the crimson mon client's auth
    handshake: crimson::mon::Connection::handle_auth_reply_more, handle_auth_done or
    do_auth_single (tracker 84453). None otherwise, such as when another daemon died
    first."""
    if 'crimson' not in (ctx.job.description or ''):
        return None
    end, end_time = failed_at(ctx)
    reported = [h for h in ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~',
                                      max_hits=1) if not end or h.line < end.line]
    if reported:
        name = re.match(OSD_NAME, re.search(WATCHDOG_FAILED, reported[0].text).group(1))
        if not name:
            return None
        cluster, osd = name.groups()
        report, limit = reported[0], stamp(LOG_TIME, reported[0])
    else:
        name = re.match(r'^osd\.(\d+)$', who)
        if not name:
            return None
        cluster, osd = ctx.facts.get('cluster') or 'ceph', name.group(1)
        report, limit = None, end_time
    if not limit:
        return None
    for log in (f'remote/*/log/{cluster}-osd.{osd}.log.gz',
                f'remote/*/log/*/{cluster}-osd.{osd}.log.gz'):
        faults = []
        for hit in ctx.search(log, SEGV.pattern, 'Got SIGSEGV on shard', max_hits=6):
            time = stamp(SEGV, hit)
            if not time or not time <= limit:
                continue
            if report and not seconds(limit) - seconds(time) <= REPORTED_WITHIN:
                continue
            if not report and not time < limit:
                continue
            faults.append(hit)
        if not faults:
            continue
        fault = faults[0]
        time = stamp(SEGV, fault)
        shard = SEGV.search(fault.text).group(3)
        window = ctx.between(max(1, fault.line - HUNT_BEFORE), fault.line + FRAMES_AFTER,
                             fault.file)
        # The backtrace after the fault, up to where a second copy of it starts again at 0.
        frames = []
        number = -1
        for hit in window:
            if hit.line <= fault.line:
                continue
            found = FRAME.search(hit.text)
            if not found:
                continue
            if int(found.group(1)) <= number:
                break
            number = int(found.group(1))
            function = re.sub(r'\[abi:\w+\]', '', found.group(2))
            frames.append((number, function, found.group(3), hit))
        mon = next((f for f in frames if f[0] <= 2 and MON_AUTH.search(frame_name(f[1]))),
                   None)
        if not mon:
            return None
        function = frame_name(mon[1])
        names = []
        for n, text, module, hit in frames:
            bare = frame_name(text)
            if not bare or module.startswith('/') or bare.startswith('0x') or \
                    NOT_FUNCTION.match(text) or RUNTIME_FRAMES.search(bare) or bare in names:
                continue
            names.append(bare)
        caller_frame = next((f for f in frames if f[0] > mon[0] and frame_name(f[1]) in names
                             and frame_name(f[1]) != function), None)
        caller = frame_name(caller_frame[1]) if caller_frame else ''
        before = [h for h in window if h.line < fault.line]
        hunted = [h for h in before if HUNT.search(h.text)]
        resets = [h for h in before if RESET.search(h.text)]
        followed = who if who and who != f'osd.{osd}' else ''
        core = next((h for program, daemon, h in cores(ctx) if daemon == followed), None) \
            if followed else None
        if report:
            first = f'osd.{osd}, the first OSD the daemon watchdog reported dead{at(report)},'
        else:
            first = f'osd.{osd}, whose core teuthology names,'
        failed = f', before the job failed at {end_time[11:]}' if end_time else ''
        sentence = (f'{first} had faulted with SIGSEGV on shard {shard} at {time[11:]}'
                    f'{failed}, in {function}' + (f', called from {caller}' if caller else '')
                    + ': its mon client crashed in its auth handshake with a monitor')
        lines = []
        if hunted:
            reset = RESET.search(resets[-1].text).group(1) if resets else ''
            lines += resets[-1:] + hunted[-1:]
            sentence += ('. Just before, ' + (f'a monitor had reset its session ({reset}) and '
                                              if reset else '')
                         + 'its hunt for a monitor had restarted: the crimson mon client looks '
                         "its pending mon connections up by the monitor's address, so an auth "
                         'step of a connection the restart had closed reached the new '
                         'connection to the same monitor, whose auth is not set up yet '
                         '(tracker 84453)')
        else:
            sentence += ("; the crimson mon client looks its pending mon connections up by "
                         "the monitor's address, so an auth step of a connection a hunt "
                         'restart closed reaches the new, unauthenticated one (tracker 84453)')
        sentence += ('. A crimson OSD writes its crash only to its own log, so teuthology.log '
                     "shows only the watchdog's reports and the core files")
        if followed:
            sentence += (f'; teuthology names the core of {followed} first, but the watchdog '
                         f'reported osd.{osd} dead first')
        lines += [fault, mon[3]] + ([caller_frame[3]] if caller_frame else [])
        lines += ([report] if report else []) + ([end] if end else []) + \
            ([core] if core else [])
        facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
                 'signal': 'SIGSEGV', 'function': function, 'function_name': function,
                 'top': ' < '.join(names[:TOP]), 'log': fault.file, 'shard': shard}
        if caller:
            facts['caller'] = caller
        return done('crimson-mon-client-auth-segv', sentence, *lines,
                    key='crimson OSD SIGSEGV in the mon client auth handshake '
                        '(crimson::mon::Connection)',
                    **facts)
    return None


def version_of(text):
    """An eversion such as 35'228, as (epoch, version), which sorts as versions do."""
    epoch, version = text.split("'")
    return int(epoch), int(version)


def sub_write_received(ctx, file, pgs, version):
    """The first line of file, a crimson OSD's own log, where its messenger received an EC
    sub-write to the PG shard pgs (such as 1.5s1) at version; None if it has none."""
    pattern = (rf'>> osd\.\d+ \S+\] <== #\d+,\d+ === MOSDECSubOpWrite\({re.escape(pgs)} '
               rf'\d+/\d+ ECSubWrite\(tid=\d+, reqid=\S+, at_version={re.escape(version)},')
    found = ctx.search(file, pattern, f'MOSDECSubOpWrite({pgs} ', max_hits=1)
    return found[0] if found else None


def reversed_sub_writes(ctx, log, limit):
    """What log, a crimson OSD's own log, shows if its first crash, logged no later than
    limit ('YYYY-MM-DD HH:MM:SS'), was the abort on ceph_assert(e.version >
    info.last_update) in PeeringState::add_log_entry, just after the append_log, on the same
    reactor, of an EC sub-write's entry older than its PG shard's log head, and its
    messenger had received the sub-write of that head before the older one, both from the
    same primary (tracker 84447): a dict of the lines and what they say. None otherwise,
    such as when it received the two in order, or had crashed before of something else."""
    asserted = ctx.search(log, ADD_LOG_ENTRY.pattern,
                          'ceph_assert(e.version > info.last_update)', max_hits=1)
    if not asserted:
        return None
    crashed = asserted[0]
    time = stamp(OSD_TIME, crashed)
    if not time or not time <= limit:
        return None
    fatal = ctx.search(crashed.file, FATAL, 'Got SIG', max_hits=1)
    if fatal and fatal[0].line < crashed.line:
        return None
    shard = ADD_LOG_ENTRY.search(crashed.text).group(1)
    window = ctx.between(max(1, crashed.line - APPEND_BEFORE), crashed.line + ABORT_AFTER,
                         crashed.file)
    appended = [h for h in window if h.line < crashed.line and APPEND_LOG.search(h.text)
                and APPEND_LOG.search(h.text).group(1) == shard]
    if not appended:
        return None
    pgs, head, entry = APPEND_LOG.search(appended[-1].text).group(2, 3, 4)
    if not version_of(entry) < version_of(head):
        return None
    newer = sub_write_received(ctx, crashed.file, pgs, head)
    older = sub_write_received(ctx, crashed.file, pgs, entry)
    if not newer or not older or not newer.line < older.line < crashed.line or \
            crashed.line - older.line > RECEIVED_BEFORE:
        return None
    primary, newer_seq = RECEIVED.search(newer.text).groups()
    sender, older_seq = RECEIVED.search(older.text).groups()
    if sender != primary:
        return None
    aborted = [h for h in window if h.line > crashed.line and ABORTED.search(h.text)]
    frame = [h for h in ctx.search(crashed.file, SUB_WRITE_FRAME,
                                   'ECBackend::handle_sub_write(', max_hits=3)
             if 0 < h.line - crashed.line <= SUB_WRITE_FRAME_AFTER]
    return {'crashed': crashed, 'appended': appended[-1], 'newer': newer, 'older': older,
            'aborted': aborted[:1], 'frame': frame[:1], 'time': time, 'shard': shard,
            'pg_shard': pgs, 'head': head, 'entry': entry, 'primary': primary,
            'newer_seq': newer_seq, 'older_seq': older_seq}


def crimson_ec_sub_write_out_of_order(ctx, who):
    """done if an OSD of the daemon watchdog's first report of dead daemons before the job
    failed (or, if it reported none, who, the OSD whose core the tree followed) shows in its
    own log, as reversed_sub_writes reads it, that it aborted on add_log_entry's e.version >
    info.last_update because its primary had sent it two EC sub-writes out of version order
    (tracker 84447). None otherwise."""
    end, end_time = failed_at(ctx)
    if not end or not end_time:
        return None
    followed = ctx.facts.get('daemon', '')
    batch = first_report(ctx, end)
    if not batch:
        if not re.match(r'^osd\.\d+$', who or ''):
            return None
        batch = [(f"{ctx.facts.get('cluster') or 'ceph'}.{who}", None)]
    for name, reported in batch:
        found = re.match(OSD_NAME, name)
        if not found:
            continue
        cluster, osd = found.groups()
        limit = stamp(LOG_TIME, reported) if reported else end_time
        if not limit or not limit <= end_time:
            continue
        for log in (f'remote/*/log/{cluster}-osd.{osd}.log.gz',
                    f'remote/*/log/*/{cluster}-osd.{osd}.log.gz'):
            shown = reversed_sub_writes(ctx, log, limit)
            if not shown:
                continue
            if reported and reported.line == batch[0][1].line:
                first = f'osd.{osd}, the first OSD the daemon watchdog reported dead{at(reported)},'
            elif reported:
                first = (f'osd.{osd}, one of the OSDs the daemon watchdog first reported '
                         f'dead{at(reported)},')
            else:
                first = f'osd.{osd}, whose core teuthology names,'
            other = followed if followed and followed != f'osd.{osd}' else ''
            core = next((h for program, daemon, h in cores(ctx) if daemon == followed), None)
            time, primary = shown['time'], shown['primary']
            entry, head, pgs = shown['entry'], shown['head'], shown['pg_shard']
            newer_seq, older_seq = shown['newer_seq'], shown['older_seq']
            sentence = (f'{first} had aborted in its own log at {time[11:]}, before the job '
                        f'failed at {end_time[11:]}, on ceph_assert(e.version > '
                        'info.last_update) in PeeringState::add_log_entry (osd/PeeringState.cc), '
                        f'as it appended the EC sub-write for {entry} to PG shard {pgs}, whose '
                        f'log was already at {head}. Its messenger had received from the '
                        f'primary {primary}, on one connection, the sub-write for {head} '
                        f'(#{newer_seq}) before the one for {entry} (#{older_seq}): the primary '
                        "sent the shard its sub-writes out of version order, as crimson's "
                        "PG::send_message_osd_cluster walks an op's batch in a "
                        "seastar::do_for_each whose future it ignores, so the next op's batch "
                        'can overtake it (tracker 84447). A crimson OSD writes its crash only to '
                        "its own log, so teuthology.log shows only the watchdog's reports and "
                        'the core files')
            if other:
                sentence += (f'; teuthology names the core of {other} first, but the watchdog '
                             f'reported osd.{osd} dead first')
            lines = ([reported] if reported else []) + [shown['newer'], shown['older'],
                                                        shown['appended'], shown['crashed']]
            lines += shown['aborted'] + shown['frame'] + [end] + ([core] if core else [])
            facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
                     'assert_function': 'PeeringState::add_log_entry',
                     'function': 'PeeringState::add_log_entry',
                     'function_name': 'PeeringState::add_log_entry',
                     'assertion': 'e.version > info.last_update',
                     'source': 'osd/PeeringState.cc', 'sub_write_order': 'newer-first',
                     'primary': primary, 'pg_shard': pgs, 'log': shown['crashed'].file,
                     'shard': shown['shard']}
            if shown['aborted']:
                facts['signal'] = 'SIGABRT'
            return done('crimson-ec-sub-write-out-of-order', sentence, *lines,
                        key='crimson EC replica abort: PeeringState::add_log_entry e.version > '
                            'info.last_update, newer sub-write received first',
                        **facts)
    return None


def newly_failed(ctx, end):
    """[(cluster, osd, line)]: the OSDs of the daemon watchdog's first report of daemons
    that died by themselves, before end: its '~0s' lines, up to its first later line, which
    says for how long one has been dead; at most FIRST_REPORT_MOST."""
    found = []
    for hit in ctx.search('teuthology.log', NEWLY_FAILED, 'is failed for ~', max_hits=16):
        seen = re.search(NEWLY_FAILED, hit.text)
        if hit.line >= end.line or seen.group(2) != '0':
            break
        who = re.match(OSD_NAME, seen.group(1))
        if who:
            found.append((who.group(1), who.group(2), hit))
    return found[:FIRST_REPORT_MOST]


def osd_own_logs(ctx, cluster, osd):
    """The archive's paths of an OSD's own log: under the host the ceph task started it on
    (its start command in teuthology.log), or, if teuthology.log does not show it, under any
    host."""
    path = f'/var/log/ceph/{cluster}-osd.{osd}.log'
    started = ctx.search('teuthology.log',
                         RUN_ON + r'.*daemon-helper \w+ .*ceph-osd .*-i ' + osd + r' 2>> '
                         + re.escape(path) + '$', path, max_hits=1)
    if started:
        host = re.search(RUN_ON, started[0].text).group(1)
        return (f'remote/{host}/log/{cluster}-osd.{osd}.log.gz',)
    return (f'remote/*/log/{cluster}-osd.{osd}.log.gz',
            f'remote/*/log/*/{cluster}-osd.{osd}.log.gz')


def extent_ends(pairs):
    """{shard: where its furthest extent ends}, of (shard, extents) pairs such as
    ('0', '0~12288(12288)')."""
    ends = {}
    for shard, extents in pairs:
        for start, length in re.findall(EXTENT, extents):
            ends[shard] = max(ends.get(shard, 0), int(start) + int(length))
    return ends


def shards_lacking(text):
    """{shard: how many bytes}: how much more of each shard the EC read whose completion
    line is text wanted (shard_want_to_read) than it read of it or padded with zeros; only
    the shards it read or padded count."""
    read = re.search(SHARDS_READ, text)
    wanted = re.search(SHARDS_WANTED, text)
    if not read or not wanted:
        return {}
    held = extent_ends(re.findall(READ_EXTENTS, read.group(1)))
    padded = extent_ends(re.findall(WANT_EXTENTS, wanted.group(2)))
    lacking = {}
    for shard, end in extent_ends(re.findall(WANT_EXTENTS, wanted.group(1))).items():
        if shard not in held and shard not in padded:
            continue
        have = max(held.get(shard, 0), padded.get(shard, 0))
        if end > have:
            lacking[shard] = end - have
    return lacking


def read_past_end_death(ctx, log):
    """How a crimson OSD's own log, log, shows it died first, as a dict with its kind and
    when ('order'): 'read-past-end' if it aborted on interval_map's insert assert just as an
    EC read completed, on the same reactor, that wanted more of its shards than they
    returned; 'unshown' if it aborted on that assert with no such read just before it;
    'other' if another crash came first. None if the log shows no crash."""
    asserted = ctx.search(log, INTERVAL_ASSERT, INTERVAL_LITERAL, max_hits=1)
    crashed = ctx.search(log, OSD_CRASHED, 'Got SIG', max_hits=1)
    if asserted and crashed and asserted[0].file != crashed[0].file:
        return None
    if crashed and (not asserted or crashed[0].line < asserted[0].line):
        logged = re.search(OSD_CRASHED, crashed[0].text)
        return {'kind': 'other', 'line': crashed[0],
                'order': (logged.group(1), logged.group(2), int(logged.group(3)))}
    if not asserted:
        return None
    hit = asserted[0]
    logged = re.search(OSD_STAMP, hit.text)
    reactor = OSD_SHARD.search(hit.text)
    if not logged or not reactor:
        return None
    order = (logged.group(1), logged.group(2), int(logged.group(3)))
    near = list(ctx.between(max(1, hit.line - COMPLETION_BEFORE), hit.line + INSERT_ABORT_AFTER,
                            hit.file))
    completing = []
    for line in near:
        shard = OSD_SHARD.search(line.text)
        if line.line < hit.line and shard and shard.group(1) == reactor.group(1) and \
                re.search(READ_COMPLETING, line.text):
            completing.append(line)
    lacking = shards_lacking(completing[-1].text) if completing else {}
    if not lacking:
        return {'kind': 'unshown', 'line': hit, 'order': order}
    pg = re.search(PG_OF, completing[-1].text)
    aborted = [h for h in near if h.line > hit.line and re.search(OSD_CRASHED, h.text)]
    frames = [h for h in ctx.search(hit.file, READ_FRAME, 'complete_read_op(',
                                    'handle_rep_read_reply(', max_hits=8)
              if 0 < h.line - hit.line <= READ_FRAMES_AFTER]
    return {'kind': 'read-past-end', 'line': hit, 'order': order,
            'died_at': f'{logged.group(1)} {logged.group(2)}', 'completing': completing[-1],
            'aborted': aborted[:1], 'frames': frames, 'lacking': lacking,
            'object': re.search(READ_COMPLETING, completing[-1].text).group(1),
            'pg': pg.group(1) if pg else '', 'shard': reactor.group(1)}


def crimson_ec_read_past_end(ctx):
    """done if, in a crimson job, the OSD that died first of those in the daemon watchdog's
    first report of daemons that died by themselves before the job failed (or, if it reported
    none, the OSD whose core the tree followed) had aborted in its own log, no later than that
    report (or the failure), on interval_map's insert assert (ceph_assert(len ==
    s.length(v))) just as an EC client read completed that wanted more of its shards than
    they returned, as read_past_end_death reads it: crimson's ECBackend::_read rounds a read
    up to whole stripes past the object's end (tracker 84449). None otherwise, such as when
    another OSD of the report died first, of another crash."""
    if 'crimson' not in (ctx.job.description or ''):
        return None
    end, end_time = failed_at(ctx)
    if not end or not end_time:
        return None
    followed = ctx.facts.get('daemon', '')
    reported = newly_failed(ctx, end)
    if reported:
        logged = re.match(LOG_TIME, reported[0][2].text)
        if not logged:
            return None
        limit = f'{logged.group(1)} {logged.group(2)}'
    else:
        name = re.match(r'^osd\.(\d+)$', followed)
        if not name:
            return None
        reported = [(ctx.facts.get('cluster') or 'ceph', name.group(1), None)]
        limit = end_time
    deaths = []
    for cluster, osd, seen in reported:
        for log in osd_own_logs(ctx, cluster, osd):
            death = read_past_end_death(ctx, log)
            if death:
                deaths.append((death['order'], osd, cluster, seen, death))
                break
    if not deaths:
        return None
    deaths.sort(key=lambda item: item[0])
    ours = [item for item in deaths if item[4]['kind'] == 'read-past-end'
            and item[4]['died_at'] <= limit]
    if not ours or ours[0][1] != deaths[0][1]:
        return None
    osd, cluster, seen, death = ours[0][1], ours[0][2], ours[0][3], ours[0][4]
    others = sorted((item[1] for item in ours[1:]), key=int)
    barked = ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts', max_hits=1)
    bark = barked[0] if barked and barked[0].line <= end.line else None
    lacking = death['lacking']
    shards = sorted(lacking, key=int)
    most = max(lacking.values())
    names = ['interval_map::insert']
    for frame in death['frames']:
        bare = re.search(READ_FRAME, frame.text).group(1)
        if bare not in names:
            names.append(bare)
    caller = names[1] if len(names) > 1 else ''
    core = next((h for program, daemon, h in cores(ctx) if daemon == followed), None) \
        if followed else None
    which = ('shards ' + ' and '.join(shards)) if len(shards) > 1 else f'shard {shards[0]}'
    held = 'they' if len(shards) > 1 else 'it'
    if seen:
        first = (f'osd.{osd}, the first to die of the OSDs the daemon watchdog first reported '
                 f'dead{at(seen)},')
    else:
        first = f'osd.{osd}, whose core teuthology names,'
    sentence = (
        f'{first} had aborted in its own log at {death["died_at"][11:]}, before the job failed '
        f'at {end_time[11:]}, on "ceph_assert(len == s.length(v))" in interval_map::insert '
        '(src/common/interval_map.h)' + (f', called from {caller}' if caller else '')
        + f', as it completed an EC client read of {death["object"]}'
        + (f' in PG {death["pg"]}' if death['pg'] else '')
        + f': the read wanted up to {most} bytes more of {which} than {held} returned, past '
        "the end of the object, because crimson's ECBackend::_read rounds a read up to whole "
        "stripes without clipping it at the object's size (tracker 84449)"
        + (f'; osd.{", osd.".join(others)} aborted the same way' if others else '')
        + (f'. The daemon watchdog barked{at(bark)}' if bark else '')
        + '. A crimson OSD writes its crash only to its own log, so teuthology.log shows only '
        "the watchdog's reports and the core files")
    if followed and followed != f'osd.{osd}':
        sentence += (f"; the core teuthology names is {followed}'s, not that of the OSD that "
                     'died first')
    lines = [death['completing'], death['line']] + death['aborted'] + death['frames'][:2]
    lines += [item[4]['line'] for item in ours[1:3]]
    lines += [h for h in (seen, bark, end, core) if h]
    cited = []
    for hit in lines:
        if all(h.file != hit.file or h.line != hit.line for h in cited):
            cited.append(hit)
    facts = {'daemon': f'osd.{osd}', 'daemon_type': 'osd', 'cluster': cluster,
             'assert_function': 'interval_map::insert',
             'function_name': 'interval_map::insert', 'assertion': 'len == s.length(v)',
             'source': 'common/interval_map.h', 'log': death['line'].file,
             'object': death['object'], 'short_shards': ' '.join(shards),
             'top': ' < '.join(names), 'shard': death['shard'],
             'dead_osds': ' '.join('osd.' + item[1]
                                   for item in sorted(ours, key=lambda item: int(item[1])))}
    if death['pg']:
        facts['pg'] = death['pg']
    if caller:
        facts['caller'] = caller
    return done('crimson-ec-read-past-object-end', sentence, *cited,
                key='crimson OSD abort: EC read wanted more of its shards than the object '
                    'holds, interval_map::insert ceph_assert(len == s.length(v))',
                **facts)


def epoch(hit):
    """When teuthology logged hit (in UTC), in seconds since 1970; None if it does not
    say."""
    time = when(hit)
    if not time:
        return None
    return ((time.toordinal() - 719163) * 86400 + time.hour * 3600 + time.minute * 60 +
            time.second)


def day_clock(stamp):
    """Seconds since 1970 as the time of day, for a sentence."""
    day = stamp % 86400
    return f'{day // 3600:02d}:{day % 3600 // 60:02d}:{day % 60:02d}'


def crimson_classic_objectstore_tool(ctx):
    """done if, in a crimson job, the OSDThrasher's kill_osd ran the classic
    ceph-objectstore-tool on the store of an OSD it had stopped, the tool then said, on that
    host, that it could not read the OSD's superblock, kill_osd raised on it, and the daemon
    watchdog saw the OSDThrasher fail and barked, all no later than the failure; with no
    daemon the watchdog reported dead by itself before the tool's failure, and no core that
    teuthology found dumped, by its file name, more than CORE_SLACK seconds before the
    thrasher stopped that OSD (trackers 84452 and 84441). The cores are then of daemons that
    crashed as they were being stopped, after the job had begun to fail. None otherwise."""
    if 'crimson' not in (ctx.job.description or ''):
        return None
    fail = failure(ctx)
    if not fail:
        return None
    raised = [h for h in ctx.search('teuthology.log', TOOL_RAISED,
                                    'Exception: ceph-objectstore-tool: ', max_hits=1)
              if re.search(TOOL_RAISED, h.text)]
    if not raised or raised[0].line > fail.line:
        return None
    unread = [h for h in ctx.search('teuthology.log', NO_SUPERBLOCK,
                                    'Failure to read OSD superblock', max_hits=1)
              if h.line < raised[0].line and re.search(NO_SUPERBLOCK, h.text)]
    if not unread:
        return None
    runs = [h for h in ctx.search('teuthology.log', TOOL_RUN,
                                  'ceph-objectstore-tool --err-to-stderr', max_hits=3)
            if h.line < unread[0].line and re.search(TOOL_RUN, h.text)]
    if not runs:
        return None
    run = runs[-1]
    host, cluster, osd, op = re.search(TOOL_RUN, run.text).groups()
    if re.search(NO_SUPERBLOCK, unread[0].text).group(1) != host:
        return None
    # A daemon that died by itself first, such as a crimson OSD that aborted, is the cause.
    died = ctx.search('teuthology.log', WATCHDOG_FAILED, 'is failed for ~', max_hits=1)
    if died and died[0].line < raised[0].line:
        return None
    gave_up = [h for h in ctx.search('teuthology.log', THRASHER_FAILED, 'OSDThrasher failed',
                                     max_hits=1)
               if raised[0].line < h.line <= fail.line]
    barked = [h for h in ctx.search('teuthology.log', BARK, 'BARK! unmounting mounts',
                                    max_hits=1)
              if raised[0].line < h.line <= fail.line]
    if not gave_up or not barked:
        return None
    killed = []
    for hit in ctx.search('teuthology.log', KILLED, 'thrasher:Killing osd ', max_hits=3):
        found = re.search(KILLED, hit.text)
        if found and found.group(1) == osd and hit.line < run.line:
            killed.append(hit)
    # A core dumped before the thrasher stopped that OSD is of a crash that came first.
    stopped = epoch(killed[-1]) if killed else epoch(run)
    dumped = []
    for hit in ctx.search('teuthology.log', CORE_FILE, 'core looks like: ', max_hits=20):
        found = re.search(CORE_FILE, hit.text)
        if found:
            dumped.append(int(found.group(2)))
    dumped.sort()
    if dumped and stopped is not None and dumped[0] < stopped - CORE_SLACK:
        return None
    meta = [h for h in ctx.search('teuthology.log', SUPERBLOCK_READ, 'osd_superblock:0# ',
                                  max_hits=2)
            if run.line < h.line <= unread[0].line and re.search(SUPERBLOCK_READ, h.text)]
    what, status = re.search(TOOL_RAISED, raised[0].text).groups()
    error = re.search(NO_SUPERBLOCK, unread[0].text).group(2)
    looked = ''
    if meta:
        wanted, code = re.search(SUPERBLOCK_READ, meta[0].text).groups()
        looked = f' (it read {wanted} and got {code})'
    stopped_by = f' killed osd.{osd}{at(killed[-1])} and' if killed else ''
    who = ctx.facts.get('daemon', '')
    core = next((h for program, daemon, h in cores(ctx) if who and daemon == who), None)
    barked_at = epoch(barked[0])
    if dumped and barked_at is not None and dumped[0] >= barked_at:
        when_dumped = (f', all dumped after the bark (the first at {day_clock(dumped[0])} '
                       'UTC, by its file name)')
    elif dumped:
        when_dumped = (f', dumped only after the thrasher stopped osd.{osd} (the first at '
                       f'{day_clock(dumped[0])} UTC, by its file name)')
    else:
        when_dumped = ''
    whose = f", {who}'s among them" if core else ''
    comma = ',' if whose or when_dumped else ''
    sentence = (f'the OSDThrasher{stopped_by} ran the classic ceph-objectstore-tool --op {op} '
                f'on the store of osd.{osd}{at(run)}, as its kill_osd does with each OSD it '
                f'stops. osd.{osd} is a crimson OSD, and the tool could not read its '
                f'superblock: "Failure to read OSD superblock: {error}"{at(unread[0])}{looked}. '
                'The classic tool looks for the superblock with snap 0, and a crimson OSD '
                'writes it with CEPH_NOSNAP, so it fails on every crimson OSD. kill_osd raised '
                f'"ceph-objectstore-tool: {what} failure with status {status}", and the daemon '
                f'watchdog saw the OSDThrasher fail{at(gave_up[0])} and barked, killing every '
                'daemon, so what the job waited for could only fail. The cores teuthology '
                f'found{whose}{when_dumped}{comma} are of daemons that crashed as they were '
                'being stopped, not the cause')
    lines = [h for h in (killed[-1] if killed else None, run, meta[0] if meta else None,
                         unread[0], raised[0], gave_up[0], barked[0], core, fail) if h]
    return done('crimson-classic-objectstore-tool', sentence, *lines,
                key='crimson OSD: the thrasher ran the classic ceph-objectstore-tool, which '
                    'cannot read its superblock',
                osd_type='crimson', tool='ceph-objectstore-tool', tool_op=op,
                tool_osd=f'osd.{osd}', cluster=cluster, thrasher_failure='kill_osd',
                tool_error='Failure to read OSD superblock')


@node('crash/signal/no-backtrace', 'Where did it crash?')
def crash_signal_no_backtrace(ctx):
    who = ctx.facts.get('daemon', '')
    if ctx.facts.get('daemon_type') == 'osd':
        # The first line of who's own log with its SIGSEGV, for the EC sub-read check below.
        faulted = None
        # A crimson OSD logs 'Got SIGABRT', not 'Caught signal', so teuthology.log has no
        # crash; its assert is in its own log.
        for log in daemon_logs(who):
            asserted = ctx.search(log, r'fixed_kv_btree\.h:\d+ : In function .*make_partial_iter'
                                       r'.*ceph_assert\(key == ret\.get_key\(\)\)',
                                  'make_partial_iter', max_hits=1)
            if asserted:
                aborted = ctx.search(asserted[0].file, r'osd - Aborting Got SIGABRT on shard \d+',
                                     'Aborting Got SIGABRT', max_hits=1)
                if aborted:
                    test = re.search(r'workunit test ([\w./-]+)', ctx.job.reason or '')
                    return done('fixed-kv-btree-key-mismatch',
                                f"{who} aborted in seastore's LBA btree{at(asserted[0])}: "
                                "ceph_assert(key == ret.get_key()) in FixedKVBtree::make_partial_iter "
                                f"(fixed_kv_btree.h), and its crash handler logged SIGABRT{at(aborted[0])}; "
                                "a crimson OSD does not log 'Caught signal', so teuthology.log shows only "
                                "its core file",
                                asserted[0], aborted[0],
                                key='osd seastore fixed_kv_btree make_partial_iter: key == ret.get_key()',
                                function='make_partial_iter', message='ceph_assert(key == ret.get_key())',
                                log=asserted[0].file,
                                **({'workunit': test.group(1)} if test else {}))

            segv = ctx.search(log, r'Got SIGSEGV on shard \d+', 'Got SIGSEGV on shard', max_hits=1)
            if segv:
                faulted = faulted or segv[0]
                send_frame = ctx.search(log, r'crimson::net::IOHandler::send\(', 'IOHandler::send', max_hits=1)
                if send_frame:
                    test = re.search(r'workunit test ([\w./-]+)', ctx.job.reason or '')
                    return done('iohandler-send-segfault',
                                f"{who} crashed with SIGSEGV in IOHandler::send{at(send_frame[0])}; "
                                "a crimson OSD does not log 'Caught signal', so teuthology.log shows only "
                                "its core file",
                                segv[0], send_frame[0],
                                key='osd crimson net IOHandler send: SIGSEGV',
                                function='crimson::net::IOHandler::send',
                                log=segv[0].file,
                                **({'workunit': test.group(1)} if test else {}))

        # A crimson OSD that died first on its pipeline stage's core assert, before the job
        # failed (tracker 74203). The core teuthology names first need not be that OSD's, so
        # this reads the log of the first OSD the watchdog reported dead.
        found = crimson_pipeline_wrong_core(ctx)
        if found:
            return found
        # A crimson EC OSD that faulted with SIGSEGV right after its sub-read was handed
        # garbage extents from a freed extent list (tracker 84439). It is asked last, so the
        # jobs the checks above place keep their answer.
        found = crimson_ec_sub_read_garbage(ctx, who, faulted)
        if found:
            return found
        # A crimson EC OSD that faulted with SIGSEGV while it recovered a pushed clone, just
        # after SnapMapper logged the clone with a garbled name from the freed push (tracker
        # 84440). It is asked after all the others, so the jobs they place keep their answer.
        found = crimson_clone_push_freed(ctx, who)
        if found:
            return found
        # A crimson EC primary of a pool over two zones that aborted on mini_flat_map's
        # range check as it filed a sub-read reply from the second zone under its absolute
        # shard (tracker 84448). It reads the OSDs of the watchdog's first report, as the core
        # teuthology names may be of an OSD that died later of something else; it is asked
        # after the checks above, so the jobs they place keep their answer.
        found = crimson_ec_read_reply_range_check(ctx)
        if found:
            return found
        # A crimson OSD, the first the watchdog reported dead, that faulted with SIGSEGV in
        # its mon client's auth handshake on a mon connection its hunt had just replaced
        # (tracker 84453); crash/client/unexplained asks the same when teuthology names no
        # core. Asked after all the others, so the jobs they place keep their answer.
        found = crimson_mon_client_auth(ctx, who)
        if found:
            return found
        # A crimson EC replica, of the OSDs the watchdog first reported dead (or the OSD
        # whose core the tree followed), that aborted on add_log_entry's e.version >
        # info.last_update because its primary had sent it two sub-writes out of version
        # order, as its messenger's receipts show (tracker 84447). Asked after all the others,
        # so the jobs they place keep their answer.
        found = crimson_ec_sub_write_out_of_order(ctx, who)
        if found:
            return found
        # A crimson EC OSD, the first to die of those the watchdog first reported dead (or
        # the OSD whose core the tree followed), that aborted on interval_map::insert's assert
        # as an EC client read completed that wanted more of its shards than they hold:
        # crimson's ECBackend::_read rounds reads up to whole stripes past the object's end
        # (tracker 84449); crash/client/unexplained asks the same where teuthology names no
        # core. Asked after all the others, so the jobs they place keep their answer.
        found = crimson_ec_read_past_end(ctx)
        if found:
            return found
    # A crimson job whose OSDThrasher ran the classic ceph-objectstore-tool on a crimson OSD
    # it had stopped: the tool could not read the superblock, kill_osd raised, and the daemon
    # watchdog barked and killed every daemon; the cores teuthology found came only after
    # (trackers 84452 and 84441). timeout/unexplained asks the same where teuthology found no
    # core. Asked for any daemon's core, after all the others, so the jobs they place keep
    # their answer.
    found = crimson_classic_objectstore_tool(ctx)
    if found:
        return found
    return unknown('none of the failures this node knows')
# learned: 2026-11-30 bob-analyst, from jenkins-build-2026-08-03_06:06:52-crimson-rados-umbrella-distro-default-trial/423414, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-11-30 bob-analyst, from jjperez-2026-10-19_08:56:15-crimson-rados-wip-perezjos-crimson-only-15-10-2026-PR71760-distro-debug-trial/657442, as the QA reviewers and the tracker, via qa_triage (bob-analyst) said
# learned: 2026-12-13 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844680, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845201, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844843, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845299, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844693, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/845254, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844747, as Claude Code for aainscow, as the reviewer said
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844730, as Claude Code for aainscow, as the reviewer said
