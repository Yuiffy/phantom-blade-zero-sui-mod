from datetime import datetime
from pathlib import Path
import tempfile
import shutil

from author import WORK, common, configure, pipeline, read, sha, write


def install():
    configure()
    build = read(WORK/'build.json')
    motion = read(WORK/'replay/evaluation.json')
    contacts = read(WORK/'replay/contacts.json')['records']
    review = read(WORK/'review.json')
    assert motion['passed'] and motion['document_sha256'] == sha(WORK/'native/final.json')
    assert len(contacts) == 6 and all(row['thigh_sum'] == 0 for row in contacts)
    assert review['preview_sha256'] == sha(WORK/'reference-comparison.jpg')
    prior, candidate = (review['measured'][key] for key in ('before', 'after'))
    assert prior['side_lower_edge_cm'] - candidate['side_lower_edge_cm'] > 4
    assert candidate['peak_stop_offset_cm'] < .05
    assert max(candidate['shorts_pixels']['stop']) <= max(prior['shorts_pixels']['stop'])
    before = common.snapshot()
    assert before == build['before'], 'Mounted files have changed'
    assert not common.game_pids(), 'Game is running'
    added = []
    try:
        # Stage on the game volume, outside its mounted directory. Windows
        # rename refuses an existing destination and exposes only complete files.
        with tempfile.TemporaryDirectory(dir=common.MODS.parent) as staging:
            for row in sorted(build['files'], key=lambda r: r['name'].endswith('.utoc')):
                name = row['name']
                staged = Path(staging)/name
                shutil.copyfile(WORK/'container'/name, staged)
                assert sha(staged) == row['sha256'] and not common.game_pids()
                dest = common.MODS/name
                staged.rename(dest)
                added.append((dest, row['sha256']))
        pipeline.verify('installed', [common.MODS])
        after = common.snapshot()
        assert after == sorted(before + build['files'], key=lambda row: row['name'].lower())
    except Exception:
        for dest, digest in reversed(added):
            if not common.game_pids() and dest.is_file() and sha(dest) == digest:
                dest.unlink()
        raise
    write(WORK/'installation.json', dict(before=before, after=after, added=build['files']))
    write(common.REPO/'evidence/jk-skirt-reference-drape/verification.json', dict(
        installed_at=datetime.now().astimezone().isoformat(), added=build['files'],
        body_payload=build['payload'], review=review, offline_motion=motion,
        contacts=[{k:v for k,v in r.items() if k != 'samples'} for r in contacts],
        game_runtime_tested=False))


if __name__ == '__main__':
    install()
