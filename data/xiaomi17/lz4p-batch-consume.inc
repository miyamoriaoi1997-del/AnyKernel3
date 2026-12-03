/* SPDX-License-Identifier: GPL-2.0-only */
/* Caller supplies the current submission's exclusively owned records.
 * src points to the immutable snapshot actually passed to the encoder.
 * A direct byte comparison also handles a vendor staging-buffer copy. */
static bool nova_consume_batch(struct nova_batch_page *pages, unsigned int nr,
			       const u8 *src, unsigned int slen,
			       u8 *dst, unsigned int *dlen)
{
	unsigned int i;

	if (!pages || nr > 16 || slen != PAGE_SIZE)
		return false;
	for (i = 0; i < nr; i++) {
		struct nova_batch_page *page = &pages[i];

		if (!page->len || page->len > 2 * PAGE_SIZE ||
		    page->len > *dlen || memcmp(src, page->src, PAGE_SIZE))
			continue;
		memcpy(dst, page->dst, page->len);
		*dlen = page->len;
		page->len = 0;
		return true;
	}
	return false;
}
