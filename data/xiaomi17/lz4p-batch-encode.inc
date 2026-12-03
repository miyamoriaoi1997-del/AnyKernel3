/* SPDX-License-Identifier: GPL-2.0-only */
/* Included in lz4p_compress.c after lz4raw_encode_buffer. Callers own
 * one private hash workspace and resident, disjoint page buffers. A zero
 * length tells the consumer to run the ordinary single-page codec. */
static void nova_encode_batch(struct nova_batch_page *pages, unsigned int nr,
			      void *workspace)
{
	unsigned int i;
	size_t len;

	if (!pages || nr > 16)
		return;
	for (i = 0; i < nr; i++)
		pages[i].len = 0;
	if (nr < 2 || !workspace || !may_use_simd())
		return;
	kernel_neon_begin();
	for (i = 0; i < nr; i++) {
		if (!pages[i].src || !pages[i].dst)
			continue;
		len = lz4raw_encode_buffer(pages[i].dst, 2 * PAGE_SIZE,
					   pages[i].src, PAGE_SIZE, workspace);
		if (len && len <= 2 * PAGE_SIZE)
			pages[i].len = len;
	}
	kernel_neon_end();
}
