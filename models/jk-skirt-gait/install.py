import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from garment import WORK, common, configure, pipeline, read, sha, write


def install():
    configure()
    build = read(WORK/'build.json')
    ev = read(WORK/'replay/evaluation.json')
    checks = read(WORK/'replay/contacts.json')['records']
    review = read(WORK/'review.json')
    assert ev['document_sha256'] == sha(WORK/'native/final.json') and ev['passed']
    assert len(checks)==6 and all(r['thigh_sum']==0 and r['visible_lining_sum']==0 for r in checks)
    assert review['image']==sha(WORK/'comparison.jpg') and review['animation']==sha(WORK/'run-comparison.gif')
    assert review['measured']['修正版']['max_stride_difference_cm'] < .8*review['measured']['上一版']['max_stride_difference_cm']
    before = common.snapshot()
    assert before == build['before'] and not common.game_pids()
    placed = []
    try:
        with tempfile.TemporaryDirectory(dir=common.MODS.parent) as folder:
            for row in sorted(build['files'],key=lambda r:r['name'].endswith('.utoc')):
                name = row['name']
                staged = Path(folder)/name
                shutil.copyfile(WORK/'container'/name, staged)
                assert sha(staged)==row['sha256'] and not common.game_pids()
                dest = common.MODS/name
                staged.rename(dest)
                placed.append((dest, row['sha256']))
        pipeline.verify('installed',[common.MODS])
        after = common.snapshot()
        assert after == sorted(before+build['files'],key=lambda r:r['name'].lower())
    except Exception:
        for dest, digest in reversed(placed):
            if dest.is_file() and not common.game_pids() and sha(dest)==digest:
                dest.unlink()
        raise
    write(WORK/'installation.json',dict(before=before,after=after,added=build['files']))
    write(common.REPO/'evidence/jk-skirt-gait/verification.json',dict(
        installed_at=datetime.now().astimezone().isoformat(),files=build['files'],body=build['payload'],
        motion=ev,contacts=[{k:v for k,v in r.items() if k!='samples'} for r in checks],
        review=review,game_runtime_tested=False))


if __name__=='__main__':
    install()
