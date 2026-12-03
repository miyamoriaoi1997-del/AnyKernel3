"""Install the batch fast path into the pinned, Nova-patched common tree."""
from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
assets = Path(__file__).resolve().parents[1] / 'data/xiaomi17'

def replace(path, before, after):
    p = root / path
    text = p.read_text()
    if text.count(before) != 1:
        raise ValueError(f'{path}: expected one exact installation point: {before!r}')
    p.write_text(text.replace(before, after))

header = root / 'include/linux/nova_lz4p_batch.h'
with header.open('x') as out:
    out.write('''/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _LINUX_NOVA_LZ4P_BATCH_H
#define _LINUX_NOVA_LZ4P_BATCH_H
#include <linux/types.h>
struct bio;
bool nova_lz4p_begin(struct bio *bio);
void nova_lz4p_end(void);
bool nova_lz4p_take(const u8 *src, unsigned int slen, u8 *dst, unsigned int *dlen);
#endif
''')
for part in ('encode', 'consume', 'submit'):
    name = f'lz4p-batch-{part}.inc'
    shutil.copyfile(assets / name, root / 'crypto/lz4p' / name)
replace('crypto/lz4p/lz4p_compress.c', 'return (size_t)(dst - dst_buffer); // bytes produced\n}\n#endif', 'return (size_t)(dst - dst_buffer); // bytes produced\n}\n#include "lz4p-batch-submit.inc"\n#endif')
replace('crypto/lz4p-crypto.c', 'static int lz4p_compress(', '#include <linux/nova_lz4p_batch.h>\n\nstatic int lz4p_compress(')
replace('crypto/lz4p-crypto.c', '\tlen = LZ4P_compress_default(', '\tif (nova_lz4p_take(src, slen, dst, dlen))\n\t\treturn 0;\n\n\tlen = LZ4P_compress_default(')
replace('block/blk-core.c', 'static void __submit_bio(', '#include <linux/nova_lz4p_batch.h>\n\nstatic void __submit_bio(')
replace('block/blk-core.c', '\t\t\tdisk->fops->submit_bio(bio);', '\t\t\tbool batch = nova_lz4p_begin(bio);\n\n\t\t\tdisk->fops->submit_bio(bio);\n\t\t\tif (batch)\n\t\t\t\tnova_lz4p_end();')
