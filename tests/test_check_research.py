"""Exercise the research register with synthetic records and the distributed checker."""
import unittest
import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from skill_paths import SKILL_SCRIPTS
import runpy

CHECK = SKILL_SCRIPTS / "research" / "check_research.py"
COLUMNS = runpy.run_path(str(CHECK))["COLUMNS"]

def write(root, name, rows):
    with (root/name).open("w", encoding="utf-8-sig", newline="") as f:
        w=csv.DictWriter(f,fieldnames=COLUMNS[name].split())
        w.writeheader()
        w.writerows(rows)

def seed():
    item=dict(object_id="box-a",name="青い箱",area="棚",priority="1",research_required="製品",variant="角の位置")
    dec=dict(object_id="box-a",status="候補",hypothesis="青い箱系",search_notes="角の形で照合",
             sources="S1",support="上辺の切り欠き",limitation="側面は見えない",dimension_basis="現物推定",
             dimensions="幅約15 cm",action="前面だけを組む",next_check="側面を探す",conflict="なし",identity_proof="")
    ref=dict(source_id="S1",object_ids="box-a",title="模擬仕様",url="https://example.org/fixture",
             locator="p.3",evidence="角の図",use="支持")
    cams=[];pts=[]
    for i in [1,2]:
        cam=dict(view=f"v{i}",source=f"{i}.jpg",role="fit",group=f"g{i}")
        cams.append(dict(cam,width=720,height=480))
        pts.append(dict(cam,observation_id=f"obs-{i}",object_id="box-a",landmark_id="corner",
                        px=160,py=145,x0=140,y0=131,x1=180,y1=177))
    point=dict(landmark_id="corner",object_id="box-a",description="手前の角",
               method="P",basis="画面内の印",status="2D限定",note="同じ角か不明")
    return dict(zip(COLUMNS,[[item],[dec],[ref],cams,pts,[point]]))

def run(tmp):
    root=tmp/"new"
    ans=[]
    def invoke(name,code,*args,fragment=None):
        c=subprocess.run([sys.executable,"-B",str(CHECK),"--root",str(root),"--json",*args],
                         capture_output=True,text=True)
        if code!=c.returncode or (fragment and fragment not in c.stdout+c.stderr):
            raise AssertionError((name,code,c.returncode,c.stdout[:300],c.stderr[:300]))
        ans.append((name,code,c.returncode))
    invoke("新規CSVを作る",0,"--init",str(root))
    invoke("上書き防止",2,"--init",str(root))
    invoke("空一覧は確定不可",2,"--seal")
    original=seed()
    def load(tables):
        for k,rows in tables.items():
            write(root,k,rows)
    load(original)
    invoke("一覧を確定",0,"--seal")
    invoke("確定済みの照合値を上書きしない",2,"--seal")
    invoke("整合した候補",0,"--item","box-a")
    invoke("詳細造形の証拠充足",0,"--stage","detail")
    invoke("一覧外の指定",2,"--item","missing")
    tests=[
        ("判断行を削除",1,1,lambda t:t.clear()),
        ("特徴点IDなし",1,5,lambda t:t.clear()),
        ("特徴点ID重複",2,5,lambda t:t.append(t[0])),
        ("特徴点の対象が一覧外",2,5,lambda t:t[0].update(object_id="unknown")),
        ("2D限定にXYZを混ぜる",1,5,lambda t:t[0].update(x_m="0")),
        ("2D限定の根拠なし",1,5,lambda t:t[0].update(note="")),
        ("2D限定に角度を残す",1,5,lambda t:t[0].update(best_acute_angle_deg="15")),
        ("仮定平面の値不足",1,5,lambda t:t[0].update(method="H")),
        ("記録した仮定平面",0,5,lambda t:t[0].update(method="H",x_m="0",y_m="2",z_m="1",note="高さを1mと仮定")),
        ("根拠のある走査点",0,5,lambda t:t[0].update(method="S",x_m="0",y_m="2",z_m="1",note="走査1 点420、側面の刻印を別視点で照合")),
        ("未知の推定法",1,5,lambda t:t[0].update(method="X")),
        ("無限座標",1,5,lambda t:t[0].update(method="S",x_m="inf",y_m="1",z_m="2")),
        ("不正な資料URL",1,2,lambda t:t[0].update(url="https://bad url")),
        ("撮影ID参照なし",1,4,lambda t:t[0].update(view="ghost")) ,
        ("判断行を二重登録",2,1,lambda t:t.append(t[0])),
        ("確定した対象名を変更",2,0,lambda t:t[0].update(name="別の箱")),
        ("型番確認へ根拠なく格上げ",1,1,lambda t:t[0].update(status="型番確認")),
        ("現物照合へのすり替え",1,1,lambda t:t[0].update(status="現物照合")),
        ("再調査",1,1,lambda t:t[0].update(status="再調査")),
        ("未記入",1,1,lambda t:t[0].update(status="")),
        ("未解決の矛盾",1,1,lambda t:t[0].update(conflict="穴が一つ多い")),
        ("棄却資料だけで候補を採用",1,2,lambda t:t[0].update(use="棄却")),
        ("資料ID違い",1,1,lambda t:t[0].update(sources="T1")),
        ("資料の該当部分なし",1,2,lambda t:t[0].update(locator="")),
        ("資料が未照合だけ",1,2,lambda t:t[0].update(use="未照合")),
        ("記録先のない資料",1,2,lambda t:t[0].update(url="missing.pdf")),
        ("汚れた寸法記載",1,1,lambda t:t[0].update(dimensions="TBD")),
        ("写真の印を消去",1,4,lambda t:t.clear()),
        ("同じ写真上で重複",1,4,lambda t:t[1].update(view="v1",source="1.jpg",group="g1")),
        ("座標が枠外",1,4,lambda t:t[0].update(px=139)),
        ("右端は半開区間",1,4,lambda t:t[0].update(px=180)),
        ("上端左端を含む",0,4,lambda t:t[0].update(px=140,py=131)),
        ("画像境界外",1,4,lambda t:t[1].update(x1=730)),
        ("非数座標",1,4,lambda t:t[1].update(py="nan")),
        ("写真の参照違い",1,4,lambda t:t[0].update(source="違う.jpg")),
        ("調査済みの未特定",0,1,lambda t:t[0].update(status="特定できず")),
        ("再確認内容が空",1,1,lambda t:t[0].update(next_check="不明")),
        ("資料の対象が一覧外",2,2,lambda t:t[0].update(object_ids="ghost")),
    ]
    for n,c,j,f in tests:
        items=seed()
        f(list(items.values())[j])
        load(items)
        invoke(n,c)
    t=seed()
    for row in (t["data/cameras.csv"]+t["data/photo-points.csv"]):
        row["role"]="review"
    load(t)
    invoke("制作区分はレビュー写真を使わない",1)
    invoke("事後確認は区分を明示",0,"--retrospective")
    t=seed()
    for row in (t["data/cameras.csv"]+t["data/photo-points.csv"]):
        row["group"]="g1"
    load(t)
    invoke("実質1方向の詳細化を止める",1,"--stage","detail")
    invoke("1方向なら仮組みに限定",0)
    t=seed()
    t["decisions.csv"][0].update(dimension_basis="比率・未測",dimensions="角を先に比べる")
    load(t)
    invoke("実測待ちは仮組みまで",0)
    invoke("未測の詳細化を保留",1,"--stage","detail")
    t=seed()
    t["decisions.csv"][0].update(status="特定できず")
    t["sources.csv"][0].update(use="該当なし",url="",locator="製造元の旧版一覧の検索",evidence="厚い縁を持つ型が見つからない")
    load(t)
    invoke("不一致の検索結果を記録",0)
    t["decisions.csv"][0].update(status="型番確認",identity_proof="色")
    load(t)
    invoke("検索不一致を型番確認に流用しない",1)
    t=seed()
    mark=t["data/landmarks.csv"][0]
    mark.update(method="T", basis="三角測量", status="位置の目安", note="",
                x_m="1.2",y_m="-2.1",z_m="0",max_error_px="2.2",
                best_acute_angle_deg="14",rms_if_2px_mm="3.2")
    load(t)
    invoke("2群で三角測量",0,"--stage","detail")
    for k,value in (("max_error_px","-0.1"),("best_acute_angle_deg","0"),
                    ("best_acute_angle_deg","91"),("rms_if_2px_mm","nan"),
                    ("status","要注意")):
        old=mark[k]
        mark[k]=value
        load(t)
        invoke("三角測量の異常 "+k+"="+value,1)
        mark[k]=old
    for row in (t["data/cameras.csv"]+t["data/photo-points.csv"]):
        row["group"]="g1"
    load(t)
    invoke("同じ群では三角測量不可",1)
    return ans


class RegisterTest(unittest.TestCase):
    def test_records_and_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            cases = run(Path(d))
            self.assertGreater(len(cases), 20)

    def test_legacy_windows_pipe(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "試験"
            def invoke(*args):
                return subprocess.run(
                    [sys.executable, "-B", str(CHECK), "--root", str(root), *args],
                    env={**os.environ, "PYTHONIOENCODING": "cp1252"},
                    capture_output=True, check=True, encoding="cp1252",
                ).stdout
            self.assertEqual(json.loads(invoke("--init", str(root)))["created"], str(root))
            for name, rows in seed().items():
                write(root, name, rows)
            invoke("--seal")
            result = json.loads(invoke("--json", "--item", "box-a"))
            self.assertEqual(result["items"][0]["name"], "青い箱")
            self.assertIn("box-a", invoke("--all"))
