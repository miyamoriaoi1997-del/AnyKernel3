#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Install the Nova beta1 policy in a pinned ACK common checkout (no network)."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

ACK = '67990037d1dc2e699900b12b5f4cefc8c92fa7de'
FILE = 'drivers/base/power/wakeup.c'
POLICY = r'''
/*
 * Nova Boeffla beta1. New implementation inspired by andip71's GPLv2
 * Boeffla Wakelock Blocker. Initial source mirror:
 * https://github.com/FirmanBell/kernel_xiaomi_platina/commit/b05cb1bc8d0cfc9e0cc49f53c27968168e4646a9
 */
#define BOEFFLA_MAX_SEC 900U
#define BOEFFLA_NAME_SIZE 128

/* Registry mutations use events_lock -> boeffla_lock. Event hooks hold
 * ws->lock -> boeffla_lock. Never take either outer lock under boeffla_lock.
 * target is only compared, never dereferenced. Removal clears it before
 * unlinking the source and before the allocator can recycle its address/ID.
 */
static DEFINE_RAW_SPINLOCK(boeffla_lock);
static u64 boeffla_removals; /* protected by events_lock */
static struct {
	struct wakeup_source *target;
	u64 session, deadline, seen, eligible, blocked, hard, active;
	int id;
	bool block;
	char name[BOEFFLA_NAME_SIZE];
	const char *reason;
} boeffla = { .id = -1, .reason = "boot" };

static void boeffla_stop(const char *reason)
{
	WRITE_ONCE(boeffla.target, NULL);
	boeffla.block = false;
	boeffla.deadline = 0;
	boeffla.reason = reason;
}

static void boeffla_expire(u64 now)
{
	if (boeffla.target && now >= boeffla.deadline)
		boeffla_stop("expired");
}

/* Called with events_lock held and IRQs disabled. */
static void boeffla_remove(struct wakeup_source *ws)
{
	boeffla_removals++;
	raw_spin_lock(&boeffla_lock);
	if (boeffla.target == ws)
		boeffla_stop("removed");
	raw_spin_unlock(&boeffla_lock);
}

static bool boeffla_skip(struct wakeup_source *ws, bool hard)
{
	bool skip = false;

	if (likely(READ_ONCE(boeffla.target) != ws))
		return false;
	raw_spin_lock(&boeffla_lock);
	boeffla_expire(ktime_get_boottime_ns());
	if (boeffla.target == ws) {
		boeffla.seen++;
		if (hard)
			boeffla.hard++;
		if (ws->active)
			boeffla.active++;
		if (!hard && !ws->active) {
			boeffla.eligible++;
			skip = boeffla.block;
			if (skip)
				boeffla.blocked++;
		}
	}
	raw_spin_unlock(&boeffla_lock);
	return skip;
}

static int boeffla_observe(unsigned int id, const char *name, unsigned int sec)
{
	struct wakeup_source *ws, *found = NULL;
	unsigned long flags;
	u64 removals;
	int idx, ret = -ENOENT;

	/* SRCU protects names and object lifetime while matching. A deletion
	 * can race SRCU readers. Validate the registry generation and commit
	 * under the writers' lock so a removed target cannot be installed.
	 */
	idx = srcu_read_lock(&wakeup_srcu);
	raw_spin_lock_irqsave(&events_lock, flags);
	removals = boeffla_removals;
	raw_spin_unlock_irqrestore(&events_lock, flags);
	list_for_each_entry_rcu_locked(ws, &wakeup_sources, entry) {
		if (ws->id == id && ws->name && !strcmp(ws->name, name)) {
			if (found) {
				ret = -ENOTUNIQ;
				goto done;
			}
			found = ws;
		}
	}
	if (!found)
		goto done;
	raw_spin_lock_irqsave(&events_lock, flags);
	raw_spin_lock(&boeffla_lock);
	boeffla_expire(ktime_get_boottime_ns());
	if (removals != boeffla_removals) {
		ret = -EAGAIN;
	} else if (boeffla.target) {
		ret = -EBUSY;
	} else if (boeffla.session == U64_MAX) {
		ret = -EOVERFLOW;
	} else {
		boeffla.session++;
		boeffla.id = id;
		strscpy(boeffla.name, name, sizeof(boeffla.name));
		boeffla.deadline = ktime_get_boottime_ns() + (u64)sec * NSEC_PER_SEC;
		boeffla.seen = boeffla.eligible = boeffla.blocked = 0;
		boeffla.hard = boeffla.active = 0;
		boeffla.block = false;
		boeffla.reason = "armed";
		WRITE_ONCE(boeffla.target, found);
		ret = 0;
	}
	raw_spin_unlock(&boeffla_lock);
	raw_spin_unlock_irqrestore(&events_lock, flags);
done:
	srcu_read_unlock(&wakeup_srcu, idx);
	return ret;
}

static int boeffla_promote(u64 session, unsigned int sec)
{
	unsigned long flags;
	u64 now;
	int ret = -ESTALE;

	raw_spin_lock_irqsave(&boeffla_lock, flags);
	now = ktime_get_boottime_ns();
	boeffla_expire(now);
	if (boeffla.target && !boeffla.block && boeffla.session == session) {
		boeffla.block = true;
		boeffla.deadline = now + (u64)sec * NSEC_PER_SEC;
		ret = 0;
	}
	raw_spin_unlock_irqrestore(&boeffla_lock, flags);
	return ret;
}

static ssize_t boeffla_control_store(struct kobject *kobj,
		struct kobj_attribute *attr, const char *buf, size_t count)
{
	char cmd[BOEFFLA_NAME_SIZE + 64], *rest, *op, *key, *ttl;
	unsigned long flags;
	unsigned int sec, id;
	u64 session;
	int ret;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (!count || count >= sizeof(cmd) || memchr(buf, '\0', count))
		return -EINVAL;
	memcpy(cmd, buf, count);
	cmd[count] = '\0';
	if (cmd[count - 1] == '\n')
		cmd[count - 1] = '\0';
	if (strpbrk(cmd, "\r\n\t"))
		return -EINVAL;
	if (!strcmp(cmd, "off")) {
		raw_spin_lock_irqsave(&boeffla_lock, flags);
		boeffla_stop("off");
		raw_spin_unlock_irqrestore(&boeffla_lock, flags);
		return count;
	}
	rest = cmd;
	op = strsep(&rest, " ");
	key = strsep(&rest, " ");
	ttl = strsep(&rest, " ");
	if (!key || !ttl || kstrtouint(ttl, 10, &sec) || !sec || sec > BOEFFLA_MAX_SEC)
		return -EINVAL;
	if (!strcmp(op, "observe")) {
		if (!rest || !*rest || strlen(rest) >= BOEFFLA_NAME_SIZE ||
		    kstrtouint(key, 10, &id) || id > INT_MAX)
			return -EINVAL;
		ret = boeffla_observe(id, rest, sec);
	} else if (!strcmp(op, "block")) {
		if (rest || kstrtou64(key, 10, &session) || !session)
			return -EINVAL;
		ret = boeffla_promote(session, sec);
	} else {
		return -EINVAL;
	}
	if (ret)
		return ret;
	return count;
}

static ssize_t boeffla_status_show(struct kobject *kobj,
		struct kobj_attribute *attr, char *buf)
{
	unsigned long flags;
	typeof(boeffla) s;
	u64 now;

	raw_spin_lock_irqsave(&boeffla_lock, flags);
	now = ktime_get_boottime_ns();
	boeffla_expire(now);
	s = boeffla;
	raw_spin_unlock_irqrestore(&boeffla_lock, flags);
	return sysfs_emit(buf,
		"mode=%s\nreason=%s\nsession=%llu\nid=%d\nname=%s\nremaining_ms=%llu\n"
		"seen=%llu\neligible=%llu\nblocked=%llu\nhard=%llu\nactive=%llu\n",
		s.target ? (s.block ? "block" : "observe") : "off", s.reason,
		s.session, s.id, s.name,
		s.target ? div_u64(s.deadline - now, NSEC_PER_MSEC) : 0ULL,
		s.seen, s.eligible, s.blocked, s.hard, s.active);
}

static struct kobj_attribute boeffla_control_attr =
	__ATTR(boeffla_control, 0200, NULL, boeffla_control_store);
static struct kobj_attribute boeffla_status_attr =
	__ATTR(boeffla_status, 0400, boeffla_status_show, NULL);
static struct attribute *boeffla_attrs[] = {
	&boeffla_control_attr.attr, &boeffla_status_attr.attr, NULL,
};
static const struct attribute_group boeffla_group = { .attrs = boeffla_attrs };

static int __init boeffla_init(void)
{
	return power_kobj ? sysfs_create_group(power_kobj, &boeffla_group) : -ENODEV;
}
late_initcall(boeffla_init);
'''


def integrate(text):
    def once(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise ValueError('unexpected ACK source around ' + repr(old[:90]))
        text = text.replace(old, new)

    once('#include "power.h"', '#include <linux/kobject.h>\n#include <linux/math64.h>\n#include <linux/timekeeping.h>\n#include "power.h"')
    once('static DEFINE_IDA(wakeup_ida);', 'static DEFINE_IDA(wakeup_ida);\n' + POLICY)
    once('\tlist_del_rcu(&ws->entry);', '\tboeffla_remove(ws);\n\tlist_del_rcu(&ws->entry);')
    for hard in ('false', 'hard'):
        old = '\tspin_lock_irqsave(&ws->lock, flags);\n\n\twakeup_source_report_event(ws, ' + hard + ');'
        new = old.replace('\twakeup_source_report_event', '\tif (boeffla_skip(ws, ' + hard + ')) {\n\t\tspin_unlock_irqrestore(&ws->lock, flags);\n\t\treturn;\n\t}\n\twakeup_source_report_event')
        once(old, new)
    return text


def install(root):
    path = root / FILE
    # Do not assume HEAD remained at the baseline after earlier CI patches.
    raw = subprocess.check_output(['git', '-C', str(root), 'show', ACK + ':' + FILE])
    output = integrate(raw.decode('utf-8')).encode('utf-8')
    current = path.read_bytes()
    if current != output:
        if current != raw:
            raise ValueError(f'{FILE}: local modifications or different baseline')
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            name = Path(tmp.name)
            tmp.write(output)
        try:
            os.chmod(name, path.stat().st_mode)
            name.replace(path)
        finally:
            name.unlink(missing_ok=True)
    print(f'{FILE}: {hashlib.sha256(raw).hexdigest()} -> {hashlib.sha256(output).hexdigest()}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    install(parser.parse_args().root)
