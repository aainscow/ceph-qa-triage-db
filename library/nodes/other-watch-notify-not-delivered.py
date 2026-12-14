import re

from qa_triage.tree.core import done, node, unknown
from qa_triage.tree.common import at

# This job, and every job the file was written for, with the path each takes.
EXAMPLES = {
    'yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844682':
        'other/watch-notify-not-delivered/watch-discarded-notify-no-watchers',
}

# qa/tasks/watch_notify_same_primary.py logs each watcher's output, as a list of its
# lines, before it checks that the watcher got both notifies, so the last one it logs is
# the watcher whose check failed. Each notify it got shows as "NOTIFY cookie <cookie>".
OUTPUT = r"INFO:tasks\.watch_notify_same_primary:\[.*'NOTIFY cookie (\d+) "
OSD_LOGS = 'remote/*/log/ceph-osd.*.log.gz'
# A crimson OSD's Notify::send_completion (src/crimson/osd/watch.cc) logs how many
# watchers it still waits on and how many timed out, then the replies it sends.
EMPTY = r'send_completion sending notify replies: \{\}\s*$'
COMPLETION = re.compile(r'send_completion -- (\d+) in progress watchers, timedout watchers (\d+)')
# The notify op a crimson PG runs on an object.
NOTIFY = re.compile(r'PG::run_executer: object (\S+) handle op notify cookie \d+')
# How many lines before the empty completion its notify op is looked for.
BACK = 80
CLOCK = re.compile(r'\d{4}-\d\d-\d\d (\d\d:\d\d:\d\d),\d+')


def clock(hit):
    """When a crimson OSD logged hit, for a sentence."""
    found = CLOCK.search(hit.text)
    return f' at {found.group(1)}' if found else ''


def object_name(hobject):
    """An object's name, from a crimson OSD's hobject such as 2:30b7a75c:::foo-0:head."""
    found = re.search(r':::(.+?)(?::head)?$', hobject)
    return found.group(1) if found else hobject


@node('other/watch-notify-not-delivered', 'Why did the watcher not get the notify?')
def other_watch_notify_not_delivered(ctx):
    outputs = ctx.search('teuthology.log', OUTPUT, 'NOTIFY cookie', max_hits=50)
    if not outputs:
        return unknown('the task logged no output of a watcher that got a notify')
    output = outputs[-1]
    if 'notify1' not in output.text or 'notify2' in output.text:
        return unknown('the watcher whose check failed did not get notify1 and miss notify2')
    cookie = re.search(OUTPUT, output.text).group(1)
    # A watcher's watch ops (watch, ping, reconnect, unwatch) name its object.
    watch_op = re.compile(r'PG::run_executer: object (\S+) handle op watch \w+ cookie '
                          + cookie + r'\b')
    reconnect = r'found existing watch watch\(cookie ' + cookie + ' '
    # PG::on_change drops each Watch of the PG on an interval change.
    dropped = ctx.search(OSD_LOGS, r'discard_state gid=(\d+) cookie=' + cookie + r'\b',
                         'cookie=' + cookie, max_hits=5)
    for drop in dropped:
        watched = ctx.search(drop.file, watch_op.pattern, 'cookie ' + cookie, max_hits=1)
        empties = [h for h in ctx.search(drop.file, EMPTY, 'sending notify replies: {}',
                                         max_hits=20) if h.line > drop.line]
        if not watched or not empties:
            continue
        empty = empties[0]
        back = [h for h in ctx.search(drop.file, reconnect,
                                      'found existing watch watch(cookie ' + cookie, max_hits=5)
                if h.line > empty.line]
        window = ctx.between(max(drop.line, empty.line - BACK), empty.line, drop.file)
        notified = [h for h in window if NOTIFY.search(h.text)]
        completed = [h for h in window if COMPLETION.search(h.text)]
        if not back or not notified or not completed:
            continue
        hobject = NOTIFY.search(notified[-1].text).group(1)
        if hobject != watch_op.search(watched[0].text).group(1) or \
                COMPLETION.search(completed[-1].text).groups() != ('0', '0'):
            continue
        gid = re.search(r'gid=(\d+)', drop.text).group(1)
        named = re.search(r'ceph-(osd\.\d+)\.log', drop.file)
        osd = named.group(1) if named else 'the OSD'
        oid = object_name(hobject)
        return done(
            'watch-discarded-notify-no-watchers',
            f'{osd}, the primary of {oid}, discarded the watch of client.{gid} (cookie {cookie}) '
            f'on an interval change{clock(drop)}. The next notify to {oid} found no watchers and '
            f'completed{clock(empty)} with no replies ("0 in progress watchers, timedout '
            'watchers 0", "sending notify replies: {}"); only after it did the watcher\'s '
            f'reconnect find the watch, still in the object_info{clock(back[0])}. The crimson '
            "OSD had not rebuilt the object's watchers from oi.watchers when it loaded the "
            'object again, so nothing held the notify for the watcher, whose output the task '
            f'logged{at(output)} with notify1 but not notify2',
            output, drop, notified[-1], completed[-1], empty, back[0],
            key='crimson watch discarded on interval change; notify completed with no watchers '
                'before the watcher reconnected',
            osd=osd, watcher=f'client.{gid}', oid=oid,
        )
    return unknown("no OSD log shows the watcher's watch discarded, then a notify to its "
                   'object completed with no watchers, then the watch found again on reconnect')
# learned: 2026-12-14 opus, from yuriw-2026-12-12_01:25:15-rados-wip-yuri6-testing-20261211.211742-main-distro-default-trial/844682, as Claude Code for aainscow, as the reviewer said
