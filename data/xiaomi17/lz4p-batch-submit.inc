/* SPDX-License-Identifier: GPL-2.0-only */
/* Built with the Nova encoder. At most one synchronous zram0 submission
 * uses this scratch space; concurrent reclaim never waits for the owner. */
#include <linux/bio.h>
#include <linux/blkdev.h>
#include <linux/highmem.h>
#include <linux/hardirq.h>
#include <linux/mutex.h>
#include <linux/sched.h>
#include <linux/moduleparam.h>
#include <linux/nova_lz4p_batch.h>

struct nova_batch_page {
	const u8 *src;
	u8 *dst;
	unsigned int len;
};
#include "lz4p-batch-encode.inc"
#include "lz4p-batch-consume.inc"

static DEFINE_MUTEX(nova_batch_lock);
static struct task_struct *nova_batch_owner;
static struct nova_batch_page nova_records[16];
static u8 nova_inputs[16][PAGE_SIZE] __aligned(64);
static u8 nova_outputs[16][2 * PAGE_SIZE] __aligned(64);
static u8 nova_hash[LZ4_MEM_COMPRESS] __aligned(64);
static unsigned int nova_count;
static bool nova_batch_enabled = true;
module_param_named(batch_enabled, nova_batch_enabled, bool, 0644);

bool nova_lz4p_begin(struct bio *bio)
{
	struct bvec_iter iter;
	struct bio_vec bv;
	unsigned int nr = 0;

	if (!READ_ONCE(nova_batch_enabled) || !in_task() ||
	    bio_op(bio) != REQ_OP_WRITE || bio->bi_iter.bi_size < 2 * PAGE_SIZE ||
	    bio->bi_iter.bi_size > 16 * PAGE_SIZE ||
	    (bio->bi_iter.bi_size & (PAGE_SIZE - 1)) ||
	    strcmp(bio->bi_bdev->bd_disk->disk_name, "zram0") ||
	    !may_use_simd() || !mutex_trylock(&nova_batch_lock))
		return false;
	bio_for_each_segment(bv, bio, iter) {
		if (nr == ARRAY_SIZE(nova_records) || bv.bv_offset || bv.bv_len != PAGE_SIZE)
			goto skip;
		memcpy_from_page(nova_inputs[nr], bv.bv_page, 0, PAGE_SIZE);
		nova_records[nr].src = nova_inputs[nr];
		nova_records[nr].dst = nova_outputs[nr];
		nr++;
	}
	if (nr < 2 || nr * PAGE_SIZE != bio->bi_iter.bi_size)
		goto skip;
	nova_encode_batch(nova_records, nr, nova_hash);
	nova_count = nr;
	WRITE_ONCE(nova_batch_owner, current);
	return true;
skip:
	mutex_unlock(&nova_batch_lock);
	return false;
}

bool nova_lz4p_take(const u8 *src, unsigned int slen, u8 *dst, unsigned int *dlen)
{
	if (!in_task() || READ_ONCE(nova_batch_owner) != current)
		return false;
	return nova_consume_batch(nova_records, nova_count, src, slen, dst, dlen);
}

void nova_lz4p_end(void)
{
	WRITE_ONCE(nova_batch_owner, NULL);
	mutex_unlock(&nova_batch_lock);
}
