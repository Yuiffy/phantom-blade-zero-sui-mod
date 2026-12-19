from datetime import datetime
import shutil
from drape import WORK,common,read,write,sha,verify


def install():
    build=read(WORK/'build.json')
    ev=read(WORK/'replay/evaluation.json')
    assert ev['passed'] and ev['document_sha256']==sha(WORK/'native/final.json')
    contacts=read(WORK/'replay/contacts.json')['records']
    assert len(contacts)==6 and all(r['thigh_sum']==0 for r in contacts)
    review=read(WORK/'review.json')
    assert review['preview_sha256']==sha(WORK/'side-comparison.jpg')
    assert max(review['measured']['new']['shorts_pixels'].values())==0
    before=common.snapshot()
    assert before==build['before'], 'Installation has changed'
    assert not common.game_pids(), 'Game is running'
    written=[]
    try:
        for row in build['files']:
            source=WORK/'container'/row['name']
            target=common.MODS/row['name']
            assert sha(source)==row['sha256'] and not common.game_pids()
            with source.open('rb') as src,target.open('xb') as dst:
                written.append((target,row['sha256']))
                shutil.copyfileobj(src,dst)
            assert sha(target)==row['sha256']
        verify('installed',[common.MODS])
        after=common.snapshot()
        expected={r['name']:r for r in before+build['files']}
        assert len(after)==len(expected) and all(r==expected[r['name']] for r in after)
    except Exception:
        for path,digest in reversed(written):
            if not common.game_pids() and sha(path)==digest:
                path.unlink()
        raise
    write(WORK/'installation.json',dict(before=before,after=after,added=build['files']))
    write(common.REPO/'evidence/jk-skirt-drape-v1/verification.json',dict(installed_at=datetime.now().astimezone().isoformat(),
          added=build['files'],installed_body_payload=build['payload'],side_review=review,offline_motion=ev,
          contacts=[{k:v for k,v in r.items() if k!='samples'} for r in contacts],game_runtime_tested=False))

if __name__=='__main__':
    install()
