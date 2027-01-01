"""디자인 시안(개발자 화면 ko.html, 12/22 쉬운 말 판) → agent/ui/app.html (#213).

시안이 바뀌면 다시 돌린다: uv run python -m ui.build_template "<시안 폴더>/ko.html" ui/app.html
바꿀 곳마다 정확히 한 번 맞는지 확인하고, 안 맞으면 멈춘다 (시안이 바뀐 곳을 사람이 보고 고치게).
"""

import re
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text(encoding="utf-8")
out = Path(sys.argv[2])
t = src


def rep(old, new, count=1):
    global t
    n = t.count(old)
    assert n == count, (n, old[:80])
    t = t.replace(old, new)


def rep_re(pat, new, flags=re.S):
    global t
    t2, n = re.subn(pat, lambda m: new, t, count=1, flags=flags)
    assert n == 1, pat[:80]
    t = t2


# ── 12/22 시안에서 아직 실제 값이 없는 것은 뺀다 (지어낸 숫자를 화면에 두지 않으려고). 실제 값이 생기면 그 줄만 지운다
# 고칠 점 추천 · 어디서 틀렸나(stage): 추천 엔진(유능한)이 원인 이름을 정한 뒤에
rep('      <section class="reco" id="reco" aria-labelledby="recoT"></section>\n', "")
rep_re(r"/\* 어디서 틀렸나: .*?\nconst RECO=\[.*?\n(?=[^ ])", "")
rep_re(r"/\* ---- 추천 ---- \*/\n.*?(?=/\* ---- results ---- \*/)", "")
rep(
    ',["find",{ko:"찾기에서 틀림"}],["make",{ko:"답 만들기에서 틀림"}],["unk",{ko:"어디서 틀렸는지 모름"}]]',
    "]",
)
rep('["find","make","unk"].includes(k)?STG[D.indexOf(d)]===k:', "")
rep('.filter(x=>p.follow===undefined||!["find","make","unk"].includes(x[0]))', "")
# "숫자·날짜 어긋남" 거르기: 대조 결과가 판정 파일에 없어서 늘 0이 된다. 실제로 셀 수 있는 "LLM이 채점"으로 둔다
rep('ko:"숫자·날짜 어긋남"', 'ko:"LLM이 채점"')
rep('(k==="llm"&&!!xo(D.indexOf(d)).grep)', '(k==="llm"&&d[4]==="llm")')
# 비교: 탭 두 개(봇 설정 · 채점기)와 다시 채점은 다음 조각. 지금은 결과 두 개를 골라 비교
rep_re(
    r'<section class="wrap" id="v-compare" hidden>.*?</section>\n    <!-- 5-1 COMPARE DETAIL -->.*?</section>\n',
    """<section class="wrap" id="v-compare" hidden>
      <div class="ph1"><div><h1>비교</h1><p>공정한 비교는 하나만 바꿔요. 질문은 같게 두고, 봇이나 채점기 중 하나만 바꿔요.</p></div></div>
      <div class="pick"><span>이전</span><select id="cA"></select><span>→ 이후</span><select id="cB"></select></div>
      <div class="fair" id="fair"></div>
      <table class="delta" id="dt"></table>
      <div class="phd" style="margin-top:34px"><h2>질문마다 보기</h2><div class="key"><em class="b">좋아짐</em><em class="w">나빠짐</em><em>같음</em></div></div>
      <div class="qgrid" id="qg"></div>
      <div class="side2" id="qd"></div>
    </section>
""",
)
rep('compare:"비교",detail:"비교",', 'compare:"비교",')
rep('a.dataset.v===(key==="detail"?"compare":key)', "a.dataset.v===key")
# 옵션 → 연결(MCP · CI): 명령이 아직 없어서 복사할 글도 두지 않는다
rep("el.value=v});snips();", "el.value=v});")
rep("cur[k]=v;snips();", "cur[k]=v;")
rep_re(r" const SNIP=\{mcp:.*?\n(?= const set=)", "")

# ── 창 껍데기: 실제 창(pywebview)이라 가짜 바탕화면 · 제목줄 · 작업표시줄은 숨김, 첫 실행 옵션 창도 안 띄움
rep(
    'var EMBED=/[?&]embed\\b/.test(location.search);if(EMBED)document.documentElement.classList.add("embed")',
    'var EMBED=true;document.documentElement.classList.add("embed","app")',
)
rep(
    "</style>",
    """/* #213: 실제 결과 */
.app .cap{display:none}.app:not(.framed) .title{display:none}.app:not(.framed) .win{grid-template-rows:minmax(0,1fr) 24px}
.app.framed .win{grid-template-rows:38px minmax(0,1fr) 24px}.app .title .wc i{cursor:default;color:#c8c8c3;width:46px;height:100%}.app .title .wc svg{display:block;shape-rendering:crispEdges}.app .title .wc i.x svg{shape-rendering:geometricPrecision;width:11px;height:11px}.app .title{cursor:default}
.rz{position:fixed;z-index:50}.rz-r{top:0;right:0;width:6px;height:100%;cursor:ew-resize}.rz-b{left:0;bottom:0;height:6px;width:100%;cursor:ns-resize}.rz-c{right:0;bottom:0;width:14px;height:14px;cursor:nwse-resize}
.app:not(.framed) .rz{display:none}\n.gear{all:unset;box-sizing:border-box;width:36px;height:36px;margin:4px 0 0 -6px;display:grid;place-items:center;border-radius:6px;color:var(--mute);cursor:pointer}.gear:hover{color:var(--ink);background:rgba(255,255,255,.06)}.gear:focus-visible{outline:2px solid var(--lime);outline-offset:1px}.app .tbtn[disabled]{opacity:.65}
.app .wrap{padding-top:clamp(24px,8vh,96px)}.app .brand{padding:6px 8px 12px}.app .menu{margin-top:max(0px,calc(clamp(24px,8vh,96px) - 25.5px))}
.todo{max-width:620px;margin:80px 0}.todo h1{margin-bottom:10px}.todo p{color:var(--mute);line-height:1.6}
.hm{font:12px "JetBrains Mono",monospace;color:var(--ink)}.hm{white-space:nowrap}.row .hm-off{all:unset;display:inline-block;vertical-align:1px;margin-left:6px;line-height:14px;font-style:normal;padding:1px 5px;border:1px solid var(--red);border-radius:3px;color:var(--red);font:10.5px "JetBrains Mono",monospace}.hm.d{color:var(--dim)}
.types{gap:16px;margin-top:14px}.types .ty{display:grid;grid-template-columns:minmax(0,1fr) auto;row-gap:7px;align-items:baseline;font-size:13px}
.types .tn{color:var(--ink)}.types .tv{display:flex;gap:4px;align-items:baseline;font-family:"JetBrains Mono",monospace}.types .tv b{font-weight:500;font-size:13px;color:var(--mute)}.types .tv b.bad{color:var(--red)}.types .tv s{text-decoration:none;font-size:11.5px;color:var(--dim);text-align:right}
.types .tb{grid-column:1/-1;height:4px;border-radius:2px;background:rgba(255,255,255,.07);overflow:hidden}.types .tb i{display:block;height:100%;border-radius:2px;background:var(--red)}
.nums.six{grid-template-columns:repeat(6,minmax(0,1fr))}
</style>""",
)

# ── 메뉴 · 아래 상태줄
rep(
    '<a href="#checks" data-v="checks"><span>검사 목록</span><em>4</em></a>',
    '<a href="#checks" data-v="checks"><span>검사 목록</span><em id="mRuns"></em></a>',
)
rep(
    '<a href="#docs" data-v="docs"><span>문서</span><em>1</em></a>',
    '<a href="#docs" data-v="docs"><span>문서</span><em></em></a>',
)
rep(
    '<div>LLM 키 <span class="ok">설정됨 ✓</span></div>',
    '<div>LLM 키 <span id="mKey"></span></div>',
)
rep(
    '<div class="status"><span id="sb1">대기</span><span>runs/r-1205-v1/verdicts.jsonl</span><span class="r">engine 127.0.0.1:8765</span>',
    '<div class="status"><span id="sb1">대기 · 결과 파일 읽음</span><span id="sbF"></span><span class="r" id="sbE"></span>',
)

# ── 검사 목록
rep(
    '<div class="mini"><div><b>4</b><span>실행한 검사</span></div><div><b id="cAvg">–</b><span>최근 검사 · 문서와 맞는 정도</span></div><div><b>83%</b><span>최고 기록 · korag v2</span></div><div><b class="mono" style="font-size:24px">$0.024</b><span>이번 주 비용</span></div></div>',
    '<div class="mini"><div><b id="cN">–</b><span>읽은 검사</span></div><div><b id="cRec">–</b><span>최근 검사 · 놓치지 않은 비율 (재현율)</span></div><div><b id="cPre">–</b><span>최근 검사 · 괜히 잡지 않은 비율 (정밀도)</span></div><div><b class="mono" style="font-size:24px" id="cCost">–</b><span>비용 합계</span></div></div>',
)
rep(
    '<th>검사</th><th>봇</th><th>질문 세트</th><th>채점</th><th>상태</th><th class="r">문서와 맞는 정도</th><th class="r">틀림</th><th class="r">시작</th>',
    '<th>검사</th><th>봇</th><th>답 파일</th><th>채점기</th><th>상태</th><th class="r">재현율 · 정밀도</th><th class="r">틀림</th><th class="r">파일 시각</th>',
)
rep(
    '<p class="note">줄을 누르면 결과가 열려요. 지어낸 예시 데이터예요.</p>',
    '<p class="note">줄을 누르면 결과가 열려요. 판정 파일 하나가 검사 하나예요.</p>',
)

# ── 결과 화면 머리 · 설정 · 숫자
rep(
    '<div class="ph1"><div><h1>결과 · 보험 약관 상담봇</h1><p><span id="rDone">–</span> 완료. 답마다 문서 몇 쪽과 견줬는지 볼 수 있어요.</p></div><div class="acts"><button class="tbtn" type="button">파일로 내보내기 (JSON)</button><a class="btn" href="#compare">바꿔 본 것 비교 →</a></div></div>',
    '<div class="ph1"><div><h1 id="rT">결과</h1><p id="rDone">–</p></div><div class="acts"><button class="tbtn" type="button" disabled title="아직 연결 안 됨">파일로 내보내기 (JSON)</button><a class="btn" href="#compare">다른 결과와 비교 →</a></div></div>',
)
rep_re(
    r'<dl class="setup">\s*<div><dt>봇</dt><dd>v1-finance.*?</dl>',
    '<dl class="setup" id="rSetup"></dl>',
)
rep_re(
    r'<section class="nums" aria-label="Result summary">.*?</section>',
    """<section class="nums six" aria-label="Result summary">
        <div class="w"><b id="rWrong">–</b><span>오답</span></div>
        <div><b id="rPart">–</b><span>부분 (사람 라벨과 견줄 때는 틀림)</span></div>
        <div><b id="rEsc">–</b><span>LLM이 채점한 답</span></div>
        <div><b id="rFail">–</b><span>채점 실패</span></div>
        <div><b id="rSec">–</b><span>답 하나당 채점 시간</span></div>
        <div><b id="rCost">–</b><span>답 하나당 비용</span></div>
      </section>""",
)
rep(
    '<div class="lh"><span>ID</span><span>질문</span><span>판정</span><span>문서와 맞음</span><span>누가 봄</span></div><div class="rows" id="rowsR"',
    '<div class="lh"><span>ID</span><span>질문</span><span>판정</span><span>사람 라벨</span><span>채점</span></div><div class="rows" id="rowsR"',
)
rep_re(
    r'<section class="card"><div class="phd"><h2>이 채점을 내 봇에 믿어도 될까요\?</h2>.*?</p></section>',
    '<section class="card" id="rCard"></section>',
)

# ── 아직 연결 안 한 화면
rep(
    '    </div>\n  </div>\n  <div class="status">',
    '    <section class="wrap" id="v-todo" hidden><div class="todo"><h1 id="todoT"></h1><p>아직 연결 안 됨. 지금은 <b>검사 목록</b>과 <b>결과</b>만 실제 결과 파일을 읽어요. 이 화면은 시안으로만 있어요.</p></div></section>\n    </div>\n  </div>\n  <div class="status">',
)

# ── 데이터: 시안 예시(D · PREV · X)를 실제 결과로
rep_re(
    r"/\* \[question, type, verdict.*?\nconst D=\[\n.*?\n\];\n",
    """/* 실제 결과 (ui/dashboard.py가 넣음, #213). D는 시안과 같은 모양:
   [question, type, verdict, grounded%(m2는 없음 → null), judge, page, bot answer, answer key, reason] */
const DATA=/*__MARKER_DATA__*/null;
let RUN=0;const D=[],H=[],SRC=[],IT=[];
""",
)
rep_re(
    r"/\* earlier run r-1204-v1.*?\nPREV\[24\]=\[\"grounded\",80\];PREV\[3\]=\[\"unknown_ok\",82\];\n",
    "const PREV=[];\n",
)
rep_re(r"const X=\{\n.*?\n 0:\{gold:.*?\}\};\n", "let X={};\n")
rep(
    'const DOCN=n=>"policy.pdf · "+(LG==="ko"?n+"쪽":"p."+n);',
    'const DOCN=(n,i)=>(SRC[i]?SRC[i]+" · ":"")+(LG==="ko"?n+"쪽":"p."+n);',
)
rep("const pgl=d[5]?DOCN(d[5])", "const pgl=d[5]?DOCN(d[5],i)")
rep(
    'jev:"Jev"};D.forEach(d=>d[4]="llm");/* m2는 모든 답을 LLM이 판정 */',
    'jev:"Jev"};\n/* 주의 딱지(flags)의 쉬운 이름. 코드 이름은 옆에 같이 보인다 */\nconst WN={not_in_bot_sources:"봇이 본 문서에는 근거가 없음",no_answer:"봇 답이 비었음",style_issue:"말투가 안 맞음",off_question:"물은 것과 답이 다름"};',
)
# 문항 목록: 근거 일치 칸 → 사람 라벨 (m2는 근거 점수가 없음)
rep(
    '<span class="sc"><i><u style="width:${d[3]}%"></u></i>${d[3]}%</span>',
    '${d[3]==null?hcell(i):`<span class="sc"><i><u style="width:${d[3]}%"></u></i>${d[3]}%</span>`}',
)
rep("<dd>${d[3]}%</dd>", '<dd>${d[3]==null?"–":d[3]+"%"}</dd>')
rep("score:+(d[3]/100).toFixed(2)", "score:d[3]==null?null:+(d[3]/100).toFixed(2)")
rep('<span class="jd">${JK[d[4]]}</sp', '<span class="jd">${JK[d[4]]||esc(d[4])}</sp')
rep('${TT({en:"Policy says",ko:"약관 원문"})}', '${TT({en:"Answer key",ko:"정답"})}')
rep(
    '`<p class="ev none">${TT({en:"No passage. This is a trap question: the right answer is to say it isn\'t covered.",ko:"문서에 없는 내용이에요. 없다고 답해야 맞아요."})}</p>`',
    '`<p class="ev none">${TT({en:"No answer key.",ko:"정답 칸이 비어 있어요."})}</p>`',
)
rep(
    "[D[3][0],D[21][0],D[13][0]].map(",
    "[D[3],D[21],D[13]].filter(Boolean).map(d=>d[0]).map(",
)

# 검사 목록 · 결과 그리기 (시안 함수를 실제 값으로 바꿈)
rep_re(
    r"/\* ---- checks ---- \*/\nfunction runsTable\(\)\{.*?\n\$\(\"runs\"\)\.addEventListener\(\"click\",e=>\{const tr=e\.target\.closest\(\"tr\"\);if\(tr\)location\.hash=tr\.dataset\.go\}\);\n",
    """/* ---- checks (실제 결과) ---- */
const pctx=x=>x==null?"–":Math.round(x*1000)/10+"%";
const usdx=x=>x==null?"–":"$"+(x<0.01?x.toFixed(5):x.toFixed(4));
const HK={"정답":"정답","부분":"부분","오답":"오답"};
const hbin=h=>h==="정답"?"맞음":(h==="부분"||h==="오답")?"틀림":null;
function hcell(i){const h=H[i],it=IT[i];if(!h)return`<span class="hm d">–</span>`;const off=it&&it.binary&&hbin(h)&&hbin(h)!==it.binary;return`<span class="hm" title="${off?"사람 라벨이 MARKER 채점과 다름":"사람 라벨이 MARKER 채점과 같음"}">${esc(HK[h]||h)}${off?`<i class="hm-off">다름</i>`:""}</span>`}
function loadRun(k){RUN=k;const r=DATA.runs[k];D.length=0;H.length=0;SRC.length=0;IT.length=0;X={};
 r.items.forEach((it,i)=>{const pg=(it.goldPages||[])[0];
  D.push([it.question||it.id,it.type||"short",it.verdict,null,it.judge||"llm",pg==null?null:pg,it.answer||"(답 없음)",it.gold||null,it.reason||""]);
  H.push(it.human);SRC.push(it.goldSource||"");IT.push(it);
  const warn=(it.flags||[]).filter(f=>f!=="judge_failed").map(f=>[f,(it.flagNotes||{})[f]||""]);
  X[i]={miss:(it.missingPoints||[]).length?it.missingPoints:undefined,warn:warn.length?warn:undefined}});
 R.sel=Math.max(0,IT.findIndex(it=>it.human&&it.binary&&hbin(it.human)!==it.binary));R.filter="all";R.page=Math.floor(R.sel/10)}
function runsTable(){const rs=DATA.runs,last=rs[0],L0=last&&last.labels;
 $("cN").textContent=rs.length;$("cRec").textContent=L0&&L0.n?pctx(L0.recall):"–";$("cPre").textContent=L0&&L0.n?pctx(L0.precision):"–";
 const tot=rs.reduce((a,r)=>a+(r.summary.costTotalUsd||0),0);$("cCost").textContent=usdx(tot);
 $("runs").innerHTML=rs.map((r,k)=>{const s=r.summary,L=r.labels;return`<tr class="${k===RUN?"cur":""}" data-k="${k}"><td class="mono">${esc(r.name)}</td><td>${esc(r.bots.join(", "))}</td><td class="mono">${esc(DATA.answersFile||"–")}</td><td class="mono">${esc(r.markerVersion)}</td><td><span class="st">완료</span></td><td class="r">${L&&L.n?pctx(L.recall)+" · "+pctx(L.precision):"–"}</td><td class="r mono">${s.wrong+s.partial} / ${s.n}</td><td class="r" style="color:var(--mute)">${esc(r.modified||"")}</td></tr>`}).join("")}
$("runs").addEventListener("click",e=>{if(!e.target.closest(".go"))return;const tr=e.target.closest("tr[data-k]");loadRun(+tr.dataset.k);runsTable();location.hash="results";route()});
""",
)
rep_re(
    r"/\* ---- results ---- \*/\nfunction results\(\)\{.*?R\.render\(\)\}\n",
    """/* ---- results (실제 결과) ---- */
const judgeName=v=>((DATA.setup&&DATA.setup.judges||[]).find(j=>j.name===v)||{}).label||"";
function card(){const r=DATA.runs[RUN],L=r.labels,el=$("rCard"),v=esc(r.markerVersion);
 const head=`<div class="phd"><h2>이 채점을 내 봇에 믿어도 될까요?</h2><span class="mono" style="font-size:12px;color:var(--mute)">${esc(DATA.labelsFile||"라벨 없음")}${L&&L.n?" · "+L.n+"줄":""}</span></div>`;
 if(!L||!L.n){el.innerHTML=head+`<p class="note">${L?"이 검사와 짝이 맞는 라벨이 없어요.":"사람 라벨 파일이 없어서 카드가 비어 있어요. --labels labels.csv를 주면 채점기와 사람 라벨을 비교해요."}</p>`;return}
 const c=L.confusion,ok=(x,f)=>x==null?"":x>=f?`<span>기준 ${Math.round(f*100)}% ✓</span>`:`<span class="flag">기준 ${Math.round(f*100)}%에 못 미침</span>`;
 const others=DATA.runs.filter(x=>x.labels&&x.labels.n);const two=others.length>1?others.map(x=>`${esc(x.name)} ${x.labels.recall_of}`).join(" · "):"";
 const twoP=others.length>1?others.map(x=>`${esc(x.name)} ${x.labels.precision_of}`).join(" · "):"";
 const ex=Object.entries(L.excluded||{}).map(([k,n])=>`${esc(k)} ${n}`).join(", ");
 el.innerHTML=head+`<table class="cm"><thead><tr><th></th><th>${v}: 틀림</th><th>${v}: 안 틀림</th></tr></thead>
 <tbody><tr><th>사람: 틀림 · 부분</th><td class="hit">${c.TP}<small>잡음</small></td><td class="miss">${c.FN}<small>놓침</small></td></tr><tr><th>사람: 맞음</th><td class="miss">${c.FP}<small>오탐</small></td><td class="hit">${c.TN}<small>통과</small></td></tr></tbody></table>
 <div class="rp"><div><b>${pctx(L.recall)}</b><span>놓치지 않았나요? 사람이 틀렸다고 한 답 중 MARKER도 잡은 비율 (재현율 · ${esc(L.recall_of)})</span>${ok(L.recall,L.floor.recall)}<span class="runs2">${two?"검사별: "+two:""}</span></div>
 <div><b>${pctx(L.precision)}</b><span>괜히 잡지 않았나요? MARKER가 틀렸다고 한 답 중 진짜 틀린 비율 (정밀도 · ${esc(L.precision_of)})</span>${ok(L.precision,L.floor.precision)}<span class="runs2">${twoP?"검사별: "+twoP:""}</span></div></div>
 <p class="note">사람이 직접 맞음, 틀림을 매긴 답 ${L.n}개로 계산해요. "부분"도 틀림으로 세요. 전부 틀림으로 찍으면 정밀도 ${pctx(L.all_wrong_precision)}.${ex?" 계산에서 뺀 줄: "+ex+".":""}</p>`}
function results(){const r=DATA.runs[RUN],s=r.summary,st=r.setup;
 $("rT").textContent="결과 · "+r.name;
 $("rDone").textContent=`${r.file} · 답 ${s.n}개 · ${r.modified||""}`;
 $("rSetup").innerHTML=`<div><dt>봇</dt><dd>${esc(r.bots.join(", "))}</dd></div>
  <div><dt>채점기</dt><dd>${esc(r.markerVersion)} <small>${esc(judgeName(r.markerVersion))}</small></dd></div>
  <div><dt>LLM</dt><dd>${esc(st.model||"–")} <small>${esc([st.reasoning_effort&&"effort "+st.reasoning_effort,st.prompt,st.grep].filter(Boolean).join(" · "))}</small>${st.mixed?'<span class="flag">설정이 섞임</span>':""}</dd></div>
  <div><dt>질문</dt><dd>${esc(DATA.answersFile||"–")} <small>${s.n}</small></dd></div>
  <div><dt>LLM 키</dt><dd>${DATA.keys.OPENAI_API_KEY?'<span class="ok">설정됨 ✓</span>':'<span style="color:var(--mute)">없음</span>'}</dd></div>
  <div><dt>비용</dt><dd class="mono">${usdx(s.costTotalUsd)}${s.costComplete?"":"<small>일부 모름</small>"}</dd></div>`;
 $("rWrong").innerHTML=s.wrong+"<s>/"+s.n+"</s>";$("rPart").innerHTML=s.partial+"<s>/"+s.n+"</s>";
 $("rEsc").innerHTML=s.toLlm+"<s>/"+s.n+"</s>";$("rEsc").title="비율 "+pctx(s.toLlmRate);$("rFail").textContent=s.judgeFailed;
 $("rSec").innerHTML=s.secondsPerAnswer==null?"–":s.secondsPerAnswer+"<s>초</s>";$("rCost").textContent=usdx(s.costPerAnswerUsd);
 const types=[...new Set(D.map(d=>d[1]))];
 $("types").innerHTML=types.map(t=>{const a=D.filter(d=>d[1]===t),w=a.filter(d=>BAD.has(d[2])).length;const r=a.length?w/a.length:0;return`<div class="ty"><span class="tn">${TYK[t]||esc(t)}</span><span class="tv"><b${w?' class="bad"':""}>${w}</b><s>/ ${a.length}</s></span><span class="tb"><i style="width:${r*100}%"></i></span></div>`}).join("");
 card();R.render()}
""",
)

# 라우터: 연결 안 한 화면은 안내로, 창 제목에 실제 검사 이름
rep(
    'Object.keys(V).forEach(k=>$("v-"+k).hidden=k!==key);',
    'Object.keys(V).forEach(k=>$("v-"+k).hidden=k!==key||TODO.has(k));$("v-todo").hidden=!TODO.has(key);if(TODO.has(key))$("todoT").textContent=V[key];',
)
rep(
    '$("wt").textContent="— "+V[key]+"";',
    '$("wt").textContent="— "+V[key]+(key==="results"?" · "+DATA.runs[RUN].name:"");',
)
rep(
    'if(key==="results")results();if(key==="questions"&&window.drawQS)drawQS();if(key==="docs"&&window.drawDocs)drawDocs();if(key==="compare")experiments();if(key==="detail")compare();if(key==="live")L.render()}',
    'if(key==="results")results()}\nconst TODO=new Set(["setup","live","compare","questions","docs","ask"]);',
)
# 시안 예시 문구 (두 번 채점) 블록은 실제 카드가 대신함
rep_re(r'\n \$\("rr2"\)\.textContent=.*?\n \$\("rp2"\)\.textContent=.*?\n', "\n")
# 시작: 가짜 실시간 시뮬레이션은 돌리지 않음
rep(
    "start();route();\n</script>",
    """if(DATA&&DATA.runs.length){loadRun(0);runsTable();$("mRuns").textContent=DATA.runs.length;
 $("mKey").innerHTML=DATA.keys.OPENAI_API_KEY?'<span class="ok">설정됨 ✓</span>':'<span style="color:var(--mute)">없음</span>';
 $("sbF").textContent=[DATA.runs[0].file,DATA.answersFile,DATA.labelsFile].filter(Boolean).join(" · ");$("sbE").textContent="marker ui "+location.host;$("mdot").hidden=true;
 if(!location.hash)location.hash="results";route()}
else{document.querySelector(".main").innerHTML='<section class="wrap"><div class="todo"><h1>결과 파일이 없어요</h1><p>uv run python -m ui.dashboard &lt;판정.jsonl&gt; --answers &lt;답.jsonl&gt;</p></div></section>'}
</script>""",
)

# 문서 화면(시안) 코드가 처음 열 때 빈 D에서 멈추지 않게
rep(
    "let csel=CH.find(c=>c.pg===31)?.id||CH[0].id",
    "let csel=CH.find(c=>c.pg===31)?.id||CH[0]?.id",
)
# 문항 번호 · 봇: 시안의 q01 대신 실제 질문 번호(W1-11)와 봇 이름
rep(
    'const qid=i=>"q"+String(i+1).padStart(2,"0");',
    'const qid=i=>IT[i]?String(IT[i].id).replace(/^T-[A-Z]+-/,""):"q"+String(i+1).padStart(2,"0");',
)
rep(
    '<span class="q">${esc(d[0])}${warnTag(i)}<small>${TYK[d[1]]}</small>',
    '<span class="q">${esc(d[0])}${warnTag(i)}<small>${TYK[d[1]]||esc(d[1])}${IT[i]?" · "+esc(IT[i].bot):""}</small>',
)
rep(
    '<div class="dh"><span class="mono">${qid(i)} · ${TYK[d[1]]}</span>',
    '<div class="dh"><span class="mono">${qid(i)} · ${TYK[d[1]]||esc(d[1])}${IT[i]?" · "+esc(IT[i].bot):""}</span>',
)
# 창 제목줄: pywebview 창(테두리 없음)에서는 시안의 제목줄을 진짜로 씀 (끌어서 옮기기 · 최소화 · 최대화 · 닫기 · 가장자리로 크기 조절)
# 브라우저로 열면 브라우저 제목줄이 있으니 숨김 (pywebviewready가 오면 framed)
rep(
    '<div class="title"><span class="ic">M</span><span class="t"><b>MARKER</b> <span id="wt">— 검사 목록</span></span><span class="wc" aria-hidden="true"><i>&#x2014;</i><i>&#x25A2;</i><i class="x">&#x2715;</i></span></div>',
    '<div class="title pywebview-drag-region" id="tbar"><span class="ic">M</span><span class="t"><b>MARKER</b> <span id="wt">— 검사 목록</span></span><span class="wc" id="wc"><i data-wc="minimize" title="최소화"><svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1"><path d="M0 5.5h10"/></svg></i><i data-wc="toggle_maximize" title="최대화 · 원래 크기"><svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1"><rect x=".5" y=".5" width="9" height="9"/></svg></i><i class="x" data-wc="close" title="닫기"><svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1"><path d="M.5.5l9 9M9.5.5l-9 9"/></svg></i></span></div><i class="rz rz-r" data-rz="r"></i><i class="rz rz-b" data-rz="b"></i><i class="rz rz-c" data-rz="c"></i>',
)
rep(
    "if(DATA&&DATA.runs.length){loadRun(0);",
    """/* pywebview 창 제목줄 · 크기 조절 */
addEventListener("pywebviewready",()=>{const api=window.pywebview.api;document.documentElement.classList.add("framed");
 $("wc").addEventListener("mousedown",e=>e.stopPropagation());
 $("wc").addEventListener("click",e=>{const b=e.target.closest("[data-wc]");if(b)api[b.dataset.wc]()});
 $("tbar").addEventListener("dblclick",e=>{if(!e.target.closest("#wc"))api.toggle_maximize()});
 document.querySelectorAll(".rz").forEach(h=>h.addEventListener("pointerdown",e=>{e.preventDefault();h.setPointerCapture(e.pointerId);
  const k=h.dataset.rz,x0=e.screenX,y0=e.screenY,w0=innerWidth,h0=innerHeight;let busy=false;
  const mv=ev=>{if(busy)return;busy=true;requestAnimationFrame(()=>{busy=false;api.resize(k==="b"?w0:w0+ev.screenX-x0,k==="r"?h0:h0+ev.screenY-y0)})};
  const up=()=>{h.removeEventListener("pointermove",mv);h.removeEventListener("pointerup",up)};
  h.addEventListener("pointermove",mv);h.addEventListener("pointerup",up)}))});
if(DATA&&DATA.runs.length){loadRun(0);""",
)
# 옵션: 테두리 있는 "⚙ 옵션" 버튼 대신 톱니 아이콘만 (VS Code 왼쪽 아래 느낌, 12/17 조영동). 톱니 모양은 Lucide "settings" (ISC)
rep(
    '<button class="tbtn optb" id="optOpen" type="button">⚙ 옵션</button>',
    '<button class="gear" id="optOpen" type="button" aria-label="옵션" title="옵션 (Ctrl+,)"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/></svg></button>',
)
# 왼쪽 메뉴 첫 줄은 본문 제목과 같은 높이 (본문 위 여백 clamp(24px,8vh,96px)에 맞춤)
# 왼쪽 메뉴: 번호 대신 아이콘, 접으면 글자만 접히고 아이콘은 그 자리에 (VS Code처럼) (메뉴 아이콘도 Lucide, ISC) (12/17 조영동). 접기 아이콘은 Lucide "panel-left" (ISC). Ctrl+B, 마지막 상태 기억
rep(
    '<div class="brand"><i></i><span>MARKER</span></div>',
    '<div class="brand"><i></i><span>MARKER</span><button class="fold" id="fold" type="button" aria-label="메뉴 접기" title="메뉴 접기 (Ctrl+B)" aria-expanded="true"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/></svg></button></div>',
)
rep(
    "</style>",
    """.fold{all:unset;box-sizing:border-box;margin-left:auto;width:28px;height:28px;display:grid;place-items:center;border-radius:6px;color:var(--dim);cursor:pointer}.fold:hover{color:var(--ink);background:rgba(255,255,255,.06)}.fold:focus-visible{outline:2px solid var(--lime);outline-offset:2px}
.body{transition:grid-template-columns .15s}@media(min-width:1001px){.body{grid-template-columns:236px minmax(0,1fr)}}.side{padding-top:6px}.body.folded{grid-template-columns:56px minmax(0,1fr)}.folded .side{padding:6px 6px 14px}
.fold{margin-right:-2px}.menu a em{min-width:20px;text-align:center}.folded .brand{padding:6px 0 12px 8.5px}.folded .brand i,.folded .brand span{display:none}.folded .fold{margin:0}
.menu a::before{display:none}.mi{display:block;width:17px;height:17px}
.folded .menu a{padding:0 0 0 14px}.folded .menu a span,.folded .menu a em,.folded .menu a .dot{display:none}
.gear{margin:4px 0 0 -7.5px}.folded .side .foot{padding:12px 0 2px}.folded .side .foot>div{display:none}.folded .gear{margin:4px 0 0 4.5px}
</style>""",
)
rep(
    "if(DATA&&DATA.runs.length){loadRun(0);",
    """/* 왼쪽 메뉴 접기 */
{const MI={checks:'<path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/><path d="M13 6h8"/><path d="M13 12h8"/><path d="M13 18h8"/>',
 setup:'<circle cx="12" cy="12" r="10"/><path d="M8 12h8"/><path d="M12 8v8"/>',
 live:'<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>',
 results:'<path d="M3 3v16a2 2 0 0 0 2 2h16"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
 compare:'<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M13 6h3a2 2 0 0 1 2 2v7"/><path d="M11 18H8a2 2 0 0 1-2-2V9"/>',
 questions:'<rect width="8" height="4" x="8" y="2" rx="1" ry="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M12 11h4"/><path d="M12 16h4"/><path d="M8 11h.01"/><path d="M8 16h.01"/>',
 docs:'<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
 ask:'<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>'};
 document.querySelectorAll(".menu a").forEach(a=>{const g=MI[a.dataset.v];if(g)a.insertAdjacentHTML("afterbegin",'<svg class="mi" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+g+'</svg>')})}
{const B=document.querySelector(".body"),F=$("fold");document.querySelectorAll(".menu a").forEach(a=>a.title=a.querySelector("span").textContent);
 const set=m=>{B.classList.toggle("folded",m);F.setAttribute("aria-expanded",String(!m));F.title=(m?"메뉴 펴기":"메뉴 접기")+" (Ctrl+B)";F.setAttribute("aria-label",m?"메뉴 펴기":"메뉴 접기");try{localStorage.setItem("marker.mini",m?"1":"")}catch(e){}};
 let m0="";try{m0=localStorage.getItem("marker.mini")||""}catch(e){}set(!!m0);
 F.addEventListener("click",()=>set(!B.classList.contains("folded")));
 addEventListener("keydown",e=>{if(e.ctrlKey&&(e.key==="b"||e.key==="B")){e.preventDefault();set(!B.classList.contains("folded"))}})}
if(DATA&&DATA.runs.length){loadRun(0);""",
)
# ── 새 검사 화면 (#235): 시안의 가짜 값 대신 진짜 봇 목록 · 키 상태 · 실행될 marker run 명령. 시작 버튼은 다음 조각
rep(
    '<p>무엇을, 어떤 문서 기준으로, 어떻게 채점할지 정해요. <span class="mono">.marker.yml</span>에 저장돼요.</p>',
    '<p>봇 · 질문 · 채점기를 골라요. 아래 <span class="mono">marker run</span> 명령과 똑같이 돌아요.</p>',
)
rep_re(
    r'<form class="form" id="setf">.*?</form>',
    """<form class="form" id="setf">
        <fieldset><legend><span>봇</span><span class="mono" id="sBotF"></span></legend>
          <label>봇 파일<select id="sBot"></select></label>
          <label>연결 방식<select disabled><option>주소로 연결 (REST API)</option></select></label>
          <label>응답 대기<input id="sWait" readonly></label>
          <label class="wide">봇 주소<input class="mono" id="sUrl" readonly></label>
          <label class="wide"><span>인증 정보 (헤더) <small>(값은 안 보여요)</small></span><input class="mono" id="sHead" readonly></label>
        </fieldset>
        <fieldset><legend><span>질문</span></legend>
          <div class="fld wide"><label for="sQ">질문 파일 <small>(JSONL · CSV, 한 줄에 질문 + 정답)</small></label><div class="qbox"><input class="mono" id="sQ" spellcheck="false" autocomplete="off" aria-describedby="sQh"><span class="qg mono" id="sQg" aria-hidden="true"></span><button type="button" class="qdir" id="sPick" title="파일 찾기" aria-label="파일 찾기"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg></button></div><small class="bad" id="sQh" role="status"></small></div>
          <label>질문 개수<select id="sLim"></select></label>
          <p class="note wide">문서에서 질문 자동 생성 · 저장한 세트는 준비 중이에요.</p>
        </fieldset>
        <fieldset><legend><span>채점</span></legend>
          <label>채점기<select id="sJudge"></select></label>
          <div class="fld">LLM<div class="keyrow"><span id="sModel"></span></div></div>
          <div class="fld">LLM 키<div class="keyrow" id="sKey"></div></div>
          <p class="note wide">문서 근거로 채점하는 기능은 준비 중이에요. 지금은 질문 파일의 정답 기준으로 채점해요.</p>
        </fieldset>
        <div class="submit"><div><p id="sNote"></p><div class="cmd" id="sCmd"></div></div><button class="btn" type="submit" id="sGo" disabled>검사 시작하고 실시간 보기 →</button></div>
        <p class="smsg" id="sMsg" role="status"></p><pre class="slog" id="sLog"></pre>
      </form>""",
)
rep(
    '$("setf").addEventListener("submit",e=>{e.preventDefault();start();location.hash="live"});',
    '$("setf").addEventListener("submit",e=>{e.preventDefault();startCheck()});',
)
rep(
    '$("cfS").textContent=L({en:"4 pages · scanned",ko:"4쪽 · 스캔본"});$("cfB").textContent=L({en:"Read failed · OCR needed",ko:"글자 못 읽음"});',
    "",
)
rep(
    'if(key==="results")results()}\nconst TODO=new Set(["setup","live",',
    'if(key==="results")results();if(key==="setup")setupView()}\nconst TODO=new Set(["live",',
)
rep(
    "</style>",
    """.form .fld{display:grid;gap:6px;font-size:12.5px;color:var(--mute)}.form label small,.form .fld small{color:var(--dim);font-size:11.5px}.keyrow .no{color:var(--red)}
.form input[readonly]{color:var(--mute)}
.form input:not([type=radio]){padding:0 14px}.form input:focus-visible,.form select:focus-visible{outline:1px solid rgba(198,244,50,.5);outline-offset:0}
.form select{appearance:none;-webkit-appearance:none;padding:0 32px 0 12px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%239a9a95' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 11px center;background-size:13px}.form .keyrow{white-space:nowrap;overflow:hidden}.submit .btn[disabled]{opacity:.45;cursor:not-allowed;white-space:nowrap}.form select:disabled{color:var(--dim)}.form .note{margin:0}
.smsg{margin:0;font-size:13px;color:var(--ink)}.smsg.bad{color:var(--red)}.slog{margin:0;font:12px "JetBrains Mono",monospace;color:var(--mute);white-space:pre-wrap;line-height:1.6}.smsg:empty,.slog:empty{display:none}
</style>""",
)
rep(
    "if(DATA&&DATA.runs.length){loadRun(0);",
    """/* ---- 새 검사 (#235): 진짜 봇 목록 · 키 상태 · 실행될 명령 ---- */
const qp=s=>/\\s/.test(s)?'"'+s+'"':s;let RUNNING=false;
function setupView(){const S=DATA.setup;if(!S)return;const bs=$("sBot");
 if(!bs.options.length){bs.innerHTML=S.bots.map((b,k)=>`<option value="${k}">${b.example?"예시 · ":""}${esc(b.file)} · ${esc(b.name)} ${esc(b.version)}</option>`).join("")||'<option value="">봇 설정 없음</option>';
  $("sJudge").innerHTML=S.judges.map(j=>`<option value="${esc(j.name)}"${j.name===S.defaultJudge?" selected":""}>${esc(j.name)} · ${esc(j.label)}${j.name===S.defaultJudge?" (기본)":""}</option>`).join("")+'<option disabled>m3 · 문서 근거로 채점 (준비 중)</option>'}
 setupFill()}
function setupFill(){const S=DATA.setup,b=S.bots[+$("sBot").value],j=$("sJudge").value,llm=S.llmJudges.includes(j);
 $("sBotF").textContent=b?b.path:"";$("sUrl").value=b?b.url:"";$("sWait").value=b&&b.timeoutSec?b.timeoutSec+" s":"기본";
 $("sHead").value=b&&b.headers.length?b.headers.map(h=>h+": ***").join(" · "):"없음";
 $("sModel").textContent=llm?S.model+" · effort "+S.effort:"쓰지 않음 (규칙만)";
 $("sKey").innerHTML=!llm?'<span style="color:var(--mute)">필요 없음</span>':DATA.keys.OPENAI_API_KEY?'<span class="ok">설정됨 ✓</span><small>.env</small>':'<span class="no">없음</span><small>.env에 OPENAI_API_KEY</small>';
 limFill();qGhost();const q=$("sQ").value.trim(),n=$("sLim").value.trim();
 $("sCmd").textContent="= "+(S.command||"uv run marker")+" run --bot "+(b?qp(b.path):"<봇.json>")+" --questions "+(q?qp(q):"<질문.jsonl>")+" --judge "+j+(n?" --limit "+n:"");
 $("sNote").textContent=(llm?"LLM 채점이라 OpenAI 키로 비용이 들어요 · ":"규칙 채점이라 키 · 비용 없이 돌아요 · ")+(n?"앞 "+n+"문항":"질문 파일 전부");
 const api=window.pywebview&&window.pywebview.api,go=$("sGo");go.disabled=!api||!b||!q||RUNNING;go.textContent=RUNNING?"검사 중…":"검사 시작하고 실시간 보기 →";
 go.title=!api?"marker ui 창에서만 돌아요":RUNNING?"검사가 돌고 있어요":!q?"질문 파일을 적어 주세요":""}
/* 검사 시작 (#237): marker run을 창 뒤에서 돌리고, 끝나면 그 결과를 검사 목록 맨 앞에 더한다 */
async function startCheck(){const api=window.pywebview&&window.pywebview.api,M=$("sMsg");if(!api||RUNNING)return;
 const r=await api.start_check({bot:$("sBot").value,questions:$("sQ").value,judge:$("sJudge").value,limit:$("sLim").value});
 if(!r.ok){M.className="smsg bad";M.textContent=r.error;return}
 LASTQ=$("sQ").value.trim(); RUNNING=true;setupFill();M.className="smsg";M.textContent="검사 중 · "+r.outDir;$("sLog").textContent="";
 const tick=async()=>{const st=await api.check_status();$("sLog").textContent=st.lines.join("\\n");
  if(st.running){setTimeout(tick,1000);return}
  RUNNING=false;setupFill();
  if(!st.hasResult){M.className="smsg bad";M.textContent="결과를 못 만들었어요. 아래 줄을 확인해 주세요";return}
  const d=await api.reload_with_last();Object.assign(DATA,{runs:d.runs,answersFile:d.answersFile,labelsFile:d.labelsFile});
  loadRun(0);runsTable();$("mRuns").textContent=DATA.runs.length;
  M.textContent="끝났어요"+(st.code?" · 중간에 멈춰서 받은 답까지만 채점했어요":"")+" · 결과로 가요";setTimeout(()=>{location.hash="results";route()},800)};
 tick()}
addEventListener("pywebviewready",()=>{if(DATA&&DATA.setup)setupView()});
["sBot","sJudge","sQ","sLim"].forEach(id=>$(id).addEventListener("input",()=>{if(id==="sQ")$("sQh").textContent="";setupFill()}));
/* 질문 파일 칸 (12/18): 흐린 글자 = 예상 경로 (방금 쓴 파일 → data/ 첫 파일, 치는 중이면 이어지는 이름). Tab으로 채운다 */
let LASTQ="";const PICKN={};
function qGuess(){const v=$("sQ").value.replace(/\\\\/g,"/"),lo=v.toLowerCase(),c=[...new Set([LASTQ,...(DATA.questionSets||[]).map(s=>s.path)].filter(Boolean))];
 if(!v)return c[0]||"";if(c.some(p=>p.toLowerCase()===lo))return"";
 return c.find(p=>p.toLowerCase().startsWith(lo))||c.find(p=>p.split("/").pop().toLowerCase().includes(lo))||""}
function qGhost(){const v=$("sQ").value,g=qGuess(),pre=g.toLowerCase().startsWith(v.replace(/\\\\/g,"/").toLowerCase());
 $("sQg").innerHTML=g?`<i>${esc(v)}</i><span>${esc(pre?g.slice(v.length):"  → "+g)}</span><kbd>Tab</kbd>`:""}
$("sQ").addEventListener("keydown",e=>{if(e.key!=="Tab"||e.shiftKey||e.ctrlKey||e.altKey)return;const g=qGuess();if(!g)return;e.preventDefault();$("sQ").value=g;$("sQh").textContent="";setupFill()});
$("sPick").addEventListener("click",async()=>{const api=window.pywebview&&window.pywebview.api;if(!api)return;const r=await api.pick_questions();if(!r)return;
 if(!r.ok){$("sQh").textContent=r.error;return}$("sQh").textContent="";PICKN[r.path]=r.n;$("sQ").value=r.path;setupFill();$("sQ").focus()});
/* 질문 개수: 시험지보다 큰 값은 못 고른다. 칸 위에서 휠로도 바뀐다 */
function limFill(){const el=$("sLim"),q=$("sQ").value.trim(),s=(DATA.questionSets||[]).find(x=>x.path===q),n=s?s.n:PICKN[q],cur=el.value;
 el.innerHTML=`<option value="">전체${n?" ("+n+"문항)":""}</option>`+[5,10,15,30,50,100].map(k=>`<option value="${k}"${n&&k>n?" disabled":""}>${k}문항</option>`).join("");
 el.value=cur;if(el.selectedIndex<0||el.options[el.selectedIndex].disabled)el.value=""}
$("sLim").addEventListener("wheel",e=>{e.preventDefault();const el=$("sLim"),d=e.deltaY>0?1:-1;let i=el.selectedIndex+d;while(el.options[i]&&el.options[i].disabled)i+=d;if(el.options[i]){el.selectedIndex=i;setupFill()}},{passive:false});
if(DATA&&DATA.runs.length){loadRun(0);""",
)
# ── 비교 (#243): 저장된 결과 두 개를 문항(questionId)으로 짝지어 지표 · 문항별 변화를 본다. 키 · 서버 없이
rep_re(
    r'function experiments\(\)\{.*?\n\$\("exp"\)\.addEventListener[^\n]*\nfunction compare\(\)\{.*?\n\$\("qg"\)\.addEventListener[^\n]*\n',
    """/* ---- 비교 (#243): 이전 · 이후 결과를 문항 번호로 짝짓는다. 공정한 비교는 봇이나 채점 중 하나만 바뀐 것 ---- */
let CQ=0;
const ctag=v=>v?vtag(v):'<span class="tag v-none"><b class="bk">판정 실패</b></span>';
function compareView(){const runs=DATA&&DATA.runs||[],A=$("cA"),B=$("cB");
 if(runs.length<2){$("fair").innerHTML='<span class="bad">비교하려면 결과가 2개 이상 있어야 해요. 새 검사를 한 번 더 돌려 주세요.</span>';$("dt").innerHTML="";$("qg").innerHTML="";$("qd").innerHTML="";return}
 if(A.options.length!==runs.length){const o=runs.map((r,k)=>`<option value="${k}">${esc(r.name)} · ${esc(r.markerVersion)}</option>`).join("");A.innerHTML=o;const p=cmpPairs()[0]||[1,0];A.value=p[0];cmpAfter(p[1]);CQ=0}
 compareDraw()}
/* "이후" 목록: "이전"에 고른 결과는 빼고, 시험지가 같은 결과를 위에 둔다. keep을 쓸 수 있으면 그대로 둔다 */
function cmpAfter(keep){const R=DATA.runs,ia=+$("cA").value,ks=R.map((_,k)=>k).filter(k=>k!==ia),ok=ks.filter(k=>cmpJoin(R[ia],R[k]).length),no=ks.filter(k=>!ok.includes(k));
 const g=(l,xs)=>xs.length?`<optgroup label="${l}">${xs.map(k=>`<option value="${k}">${esc(R[k].name)} · ${esc(R[k].markerVersion)}</option>`).join("")}</optgroup>`:"";
 const best=cmpPairs().find(p=>p[0]===ia||p[1]===ia),to=ks.includes(keep)&&(ok.includes(keep)||!ok.length)?keep:best?best[0]===ia?best[1]:best[0]:ks[0];
 $("cB").innerHTML=g("같은 시험지",ok)+g("다른 시험지 (비교 안 됨)",no);$("cB").value=to}
/* 같은 문항 = 번호가 같고 질문 글자도 같음 (다른 시험지의 q1끼리 짝짓지 않게) */
function cmpJoin(a,b){const ma=new Map(a.items.map(x=>[String(x.id),x]));return b.items.map(y=>[ma.get(String(y.id)),y]).filter(([x,y])=>x&&(!x.question||!y.question||x.question===y.question))}
/* 비교할 만한 짝 [이전, 이후]: 시험지가 같고 봇이나 채점 하나만 바뀐 것 → 시험지만 같은 것 → 일부만 겹치는 것, 그 안에서는 최신 먼저 */
function cmpPairs(){const R=DATA.runs,out=[];for(let j=0;j<R.length;j++)for(let i=j+1;i<R.length;i++){const a=R[i],b=R[j],n=cmpJoin(a,b).length;if(!n)continue;
  const all=n===a.items.length&&n===b.items.length,ch=(a.botVersions.join()!==b.botVersions.join())+(a.markerVersion!==b.markerVersion);out.push([i,j,n,all?(ch===1?0:1):2])}
 return out.sort((x,y)=>x[3]-y[3])}
function compareDraw(){const runs=DATA.runs,a=runs[+$("cA").value],b=runs[+$("cB").value];
 const pairs=cmpJoin(a,b);
 const same=pairs.length,sameQ=same===a.items.length&&same===b.items.length,sameJ=a.markerVersion===b.markerVersion,sameBot=a.botVersions.join()===b.botVersions.join();
 const changed=[!sameBot&&"봇",!sameJ&&"채점기"].filter(Boolean);
 $("fair").innerHTML=`<span>질문 <b>${sameQ?"같음":"겹치는 문항 "+same+"개"}</b>${sameQ?" ✓":""}</span><span>채점기 <b>${esc(a.markerVersion)} ${sameJ?"=":"→"} ${esc(b.markerVersion)}</b>${sameJ?" ✓":""}</span><span>봇 <b>${esc(a.botVersions.join(", "))} ${sameBot?"=":"→"} ${esc(b.botVersions.join(", "))}</b>${sameBot?" ✓":""}</span>`
  +(changed.length>1?'<span class="bad">봇과 채점기가 둘 다 바뀌어서 무엇 때문에 달라졌는지 알 수 없어요. 하나만 바꿔서 다시 돌려 주세요.</span>':changed.length?`<span>바뀐 것 <b>${changed[0]}만</b></span>`:"");
 $("qgH").hidden=!same;
 if(!same){$("dt").innerHTML="";$("qg").innerHTML="";const ps=cmpPairs().slice(0,3),nm=r=>r.botVersions.join(", ")+" · "+r.markerVersion+" ("+r.modified+")";
  $("qd").innerHTML=`<div class="cmpE"><p>고른 두 결과는 시험지가 달라서 비교할 문항이 없어요. ${ps.length?"시험지가 같은 짝을 골라 보세요.":"같은 질문 파일로 검사를 한 번 더 돌리면 비교할 수 있어요."}</p>${ps.map(p=>`<button type="button" class="tbtn" data-a="${p[0]}" data-b="${p[1]}">${esc(nm(DATA.runs[p[0]]))} → ${esc(nm(DATA.runs[p[1]]))} · ${p[2]}문항</button>`).join("")}</div>`;return}
 const pa=pairs.map(p=>p[0]),pb=pairs.map(p=>p[1]),cnt=(xs,f)=>xs.filter(f).length,pct=xs=>Math.round(100*cnt(xs,x=>GOOD.has(x.verdict))/xs.length);
 const types=[...new Set(pb.map(x=>x.type).filter(Boolean))];
 const rows=[["정답률",pct(pa),pct(pb),1,"%"],["오답",cnt(pa,x=>BAD.has(x.verdict)),cnt(pb,x=>BAD.has(x.verdict)),-1,""],["부분",cnt(pa,x=>x.verdict==="partial"),cnt(pb,x=>x.verdict==="partial"),-1,""],["판정 실패",cnt(pa,x=>!x.verdict),cnt(pb,x=>!x.verdict),-1,""],
  ...types.map(t=>[(TYK[t]||t)+" 중 오답",cnt(pa,x=>x.type===t&&BAD.has(x.verdict)),cnt(pb,x=>x.type===t&&BAD.has(x.verdict)),-1,""])];
 $("dt").innerHTML=`<thead><tr><th>겹치는 질문 ${same}개</th><th class="r">${esc(a.name)}</th><th class="r">${esc(b.name)}</th><th class="r">변화</th></tr></thead><tbody>${rows.map(([l,x,y,dir,u])=>{const d=y-x,good=d*dir>0;return`<tr><td>${l}</td><td class="r">${x}${u}</td><td class="r">${y}${u}</td><td class="r"><span class="${good?"up":d?"dn":""}">${d>0?"+":""}${d}${u}${good?" ↗":d?" ↘":""}</span></td></tr>`}).join("")}</tbody>`;
 if(CQ>=same)CQ=0;
 $("qg").innerHTML=pairs.map(([x,y],i)=>{const dv=rank(y.verdict)-rank(x.verdict),[c,l]=dv>0?["b","좋아짐"]:dv<0?["w","나빠짐"]:GOOD.has(y.verdict)?["g","그대로 정답"]:BAD.has(y.verdict)?["sb","그대로 오답"]:["","그대로 부분 · 판정 실패"];return`<button type="button" class="${c}" data-i="${i}" aria-pressed="${i===CQ}" title="${esc(String(y.id))} · ${l}">${i+1}</button>`}).join("");
 const [x,y]=pairs[CQ];
 $("qd").innerHTML=`<div><div class="lb"><span>${esc(String(y.id))} · 이전 · ${esc(a.name)}</span>${ctag(x.verdict)}</div><p>${esc(x.question||"")}</p><p>${esc(x.answer||"(답 없음)")}</p><p class="why">${esc(x.reason||"")}</p></div><div><div class="lb"><span>이후 · ${esc(b.name)}</span>${ctag(y.verdict)}</div><p>${esc(y.question||"")}</p><p>${esc(y.answer||"(답 없음)")}</p><p class="why">${esc(y.reason||"")}</p></div>`}
$("cA").addEventListener("change",()=>{cmpAfter(+$("cB").value);CQ=0;compareDraw()});$("cB").addEventListener("change",compareDraw);
$("qg").addEventListener("click",e=>{const b=e.target.closest("button");if(!b)return;CQ=+b.dataset.i;compareDraw()});
""",
)
rep('const TODO=new Set(["live","compare",', 'const TODO=new Set(["live",')
rep(
    'if(key==="setup")setupView()}',
    'if(key==="setup")setupView();if(key==="compare")compareView()}',
)

# ── 시험지 (#245): data/ 아래 질문 파일을 실제로 읽어 보여 준다 (정답 · 필수/곁가지 · 근거 쪽). 키 · 서버 없이
rep_re(
    r' const SETS=\[\{id:"finance-auto-1".*?\n \$\("qchips"\)\.addEventListener\("click",[^\n]*\n',
    """ /* 시험지 (#245): DATA.questionSets = data/ 아래 질문 파일 (ui/dashboard.py question_sets) */
 let cs=0,qf="all";
 $("qsT").textContent="시험지";$("qsP").textContent="MARKER가 봇에게 묻는 질문 파일이에요. data/ 아래 질문 파일(JSONL)을 읽어요. 질문마다 정답과 근거 쪽이 있어요.";
 const QS=()=>(DATA&&DATA.questionSets)||[];
 window.drawQS=()=>{const S=QS();
  if(!S.length){$("qsUse").hidden=true;$("qsets").innerHTML="";$("qchips").innerHTML="";$("qsMeta").textContent="";$("qhead").innerHTML="";$("qrows").innerHTML='<tr><td style="color:var(--mute)">질문 파일이 없어요. data/ 아래에 질문 파일(JSONL, 한 줄에 id · text · gold_answer)을 두세요.</td></tr>';return}
  if(cs>=S.length)cs=0;const set=S[cs],rows=set.rows;
  $("qsets").innerHTML=S.map((x,k)=>`<button type="button" data-s="${k}" aria-pressed="${k===cs}"><b>${esc(x.name)}</b><span>${x.n}문항${x.truncated?" · 앞 "+x.rows.length+"개만 보여요":""} · ${esc(x.dir)}</span></button>`).join("");
  const F=[["all","전체"],...[...new Set(rows.map(r=>r.type).filter(Boolean))].map(t=>[t,TYK[t]||t])];
  if(!F.some(f=>f[0]===qf))qf="all";
  const vis=rows.filter(r=>qf==="all"||r.type===qf);
  $("qchips").innerHTML=F.map(([k,l])=>`<button class="chip" type="button" data-k="${esc(k)}" aria-pressed="${qf===k}">${esc(l)}<em>${rows.filter(r=>k==="all"||r.type===k).length}</em></button>`).join("");
  $("qsMeta").textContent=set.path;$("qsUse").hidden=false;$("qsUse").title=set.path+"을 질문 파일로 넣고 새 검사 화면을 열어요";
  $("qhead").innerHTML=`<tr><th>ID</th><th>질문</th><th>유형</th><th>정답 <span style="font-weight:400;color:var(--dim);margin-left:8px">● 필수 · ○ 곁가지</span></th><th class="r">근거</th></tr>`;
  $("qrows").innerHTML=vis.map(r=>`<tr><td class="mono" style="color:var(--mute)">${esc(r.id)}</td><td>${esc(r.text||"")}</td><td style="color:var(--mute)">${esc(TYK[r.type]||r.kind||r.type||"—")}</td><td class="exp">${r.gold?esc(r.gold):r.type==="trap"?"문서에 없음. 없다고 답해야 함.":"—"}${r.facts.length?`<div class="gf" title="goldFacts">${r.facts.map(g=>`<i class="${g[1]?"core":"side"}">${esc(g[0])}</i>`).join("")}</div>`:""}</td><td class="r mono" style="color:var(--mute)">${r.pages.length?esc((r.source?r.source+" · ":"")+r.pages.map(PGL).join(", ")):"—"}</td></tr>`).join("")};
 $("qsets").addEventListener("click",e=>{const b=e.target.closest("button");if(b){cs=+b.dataset.s;qf="all";drawQS()}});
 $("qsUse").addEventListener("click",()=>{const s=QS()[cs];location.hash="setup";route();$("sQ").value=s.path;setupFill()});
 $("qchips").addEventListener("click",e=>{const b=e.target.closest(".chip");if(b){qf=b.dataset.k;drawQS()}});
""",
)
rep('const TODO=new Set(["live","questions",', 'const TODO=new Set(["live",')
rep(
    'if(key==="compare")compareView()}',
    'if(key==="compare")compareView();if(key==="questions"&&window.drawQS)drawQS()}',
)

# ── 실시간 (#247): 검사 시작으로 돌린 marker run을 1초마다 읽어, 문항마다 질문 · 봇 답 · 판정을 한 줄씩 흘려 보여 준다
# (결과 화면과 겹치지 않게 목록 · 상세 대신 피드, 12/18 조영동)
rep_re(
    r'<section class="wrap" id="v-live" hidden>.*?</section>\n\n    <!-- 4 RESULTS -->',
    """<section class="wrap" id="v-live" hidden>
      <div class="ph1"><div><h1 id="lvH">실시간</h1><p id="lvP"></p></div>
        <div class="acts"><div class="prog"><div class="lb"><span class="live" id="lv"><i></i><span id="pT">대기</span></span><span class="mono" id="pN"></span></div><div class="bar"><i id="pB"></i></div></div><button class="tbtn" id="pause" type="button" hidden>멈추기</button><a class="btn" id="lvGo" href="#results" hidden>결과 보기 →</a></div></div>
      <section class="nums" aria-label="지금까지">
        <div><b id="nDone">0</b><span>채점한 문항</span></div>
        <div><b id="nOk">0</b><span>정답</span></div>
        <div><b id="nPart">0</b><span>부분</span></div>
        <div class="w"><b id="nWrong">0</b><span>오답</span></div>
        <div><b id="nAvg">–</b><span>지금까지 정답률</span></div>
      </section>
      <div class="phd lvbar"><div class="chips" id="lvF"></div><label class="lvfol"><input type="checkbox" id="lvFol" checked> 맨 아래 따라가기</label></div>
      <p class="smsg bad" id="lvM" hidden></p>
      <div class="feed" id="feed" tabindex="0" aria-label="문항 피드"></div>
    </section>

    <!-- 4 RESULTS -->""",
)
rep(
    "</style>",
    """.lvbar{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-top:18px}.lvfol{display:flex;align-items:center;gap:7px;font-size:12.5px;color:var(--mute);cursor:pointer}.lvfol input{accent-color:var(--lime);margin:0}
.prog .lb .live{font-size:12.5px;gap:7px}#v-live [hidden]{display:none}
#v-live:not([hidden]){display:flex;flex-direction:column;height:100%;box-sizing:border-box;padding-bottom:14px}.feed{flex:1 1 0;min-height:240px;overflow-y:auto;border-top:1px solid var(--hair);margin-top:10px}.feed:focus-visible{outline:1px solid var(--hair2)}
.fi{display:grid;grid-template-columns:52px minmax(0,1fr) 168px;gap:14px;padding:13px 10px;border-bottom:1px solid var(--hair);cursor:pointer}.fi:hover{background:var(--bg2)}
.fi.bad{box-shadow:inset 2px 0 0 var(--red)}.fi.part{box-shadow:inset 2px 0 0 var(--amber)}
.fi .id{font:12px/1.7 "JetBrains Mono",monospace;color:var(--mute)}.fi p{margin:0;line-height:1.55;overflow-wrap:anywhere}.fi p+p{margin-top:3px}
.fi .fl{display:inline-block;width:44px;color:var(--dim);font-size:12px}.fi .a,.fi .g,.fi .y{color:var(--mute);font-size:13.5px}
.fi:not(.open) .a,.fi:not(.open) .g{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}.fi:not(.open) .y{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fi .wait{font-size:12.5px;color:var(--mute)}.fi.now{cursor:default}.fi.now .wait::before{content:"";display:inline-block;width:7px;height:7px;margin-right:7px;border-radius:50%;background:var(--lime);animation:pulse 1.6s infinite}
@media(prefers-reduced-motion:reduce){.fi.now .wait::before{animation:none}}
</style>""",
)
rep(
    'const L=List({chips:"chipsL",rows:"rowsL",pager:"pagerL",det:"detL",shown:()=>shown,follow:true});\n',
    "",
)
rep(
    "let shown=0,timer=null,paused=false,finishedAt=null;\n",
    "",
)
rep_re(
    r"function liveNums\(\)\{.*?\n\$\(\"pause\"\)\.addEventListener\(\"click\",[^\n]*\n",
    """/* 실시간 (#247): LIVE = 마지막 check_status. 피드는 새 줄만 붙이고 바뀐 줄만 다시 그린다 (몇백 문항이어도 스크롤이 안 튀게) */
let LIVE=null;const FEED={run:null,key:[],filter:"all",follow:true};
const fkind=x=>!x.judged?(x.error?"err":x.noGold?"skip":"wait"):x.verdict?bucket(x.verdict):"fail";
const FKT={wait:"채점 중…",err:"봇 오류",skip:"정답이 없어 채점 안 함",fail:"판정 실패"};
function feedRow(x){const k=fkind(x),li=(l,c,t)=>t?`<p class="${c}"><span class="fl">${l}</span>${esc(t)}</p>`:"";
 return`<span class="id">${esc(String(x.id))}</span><div><p>${esc(x.question||"")}</p>${li("봇 답","a",x.error?"(봇 오류) "+x.error:x.answer||"(빈 답)")}${k==="bad"||k==="part"?li("정답","g",x.gold||(x.type==="trap"?"문서에 없음. 없다고 답해야 함.":"")):""}${li("이유","y",x.reason)}</div><div>${FKT[k]?`<span class="wait">${FKT[k]}</span>`:vtag(x.verdict)}</div>`}
function feedDraw(st){const F=$("feed"),its=st.items||[];
 if(FEED.run!==(st.outDir||null)){FEED.run=st.outDir||null;FEED.key=[];FEED.filter="all";FEED.follow=true;$("lvFol").checked=true;F.innerHTML=""}
 F.querySelector(".now")?.remove();F.querySelector(".empty")?.remove();
 its.forEach((x,i)=>{const k=fkind(x),key=k+"|"+x.verdict;if(FEED.key[i]===key||(k==="wait"&&FEED.key[i]))return;FEED.key[i]=key;
  let el=F.querySelector(`[data-i="${i}"]`);if(!el){el=document.createElement("div");el.dataset.i=i;F.append(el)}
  el.className="fi "+k+(el.classList.contains("open")?" open":"");el.dataset.k=k;el.innerHTML=feedRow(x)});
 const c={all:its.length,good:0,part:0,bad:0};its.forEach(x=>{const k=fkind(x);if(k in c)c[k]++});
 $("lvF").innerHTML=[["all","전체"],["good","정답"],["part","부분"],["bad","오답"]].map(([k,l])=>`<button class="chip" type="button" data-k="${k}" aria-pressed="${FEED.filter===k}">${l}<em>${c[k]}</em></button>`).join("");
 let vis=0;F.querySelectorAll("[data-i]").forEach(el=>{el.hidden=FEED.filter!=="all"&&el.dataset.k!==FEED.filter;if(!el.hidden)vis++});
 const last=its[its.length-1],now=st.current&&!(last&&fkind(last)==="wait"&&!(its.length>1&&fkind(its[its.length-2])==="wait"))?st.current:null;
 if(now&&FEED.filter==="all")F.insertAdjacentHTML("beforeend",`<div class="fi now"><span class="id">${esc(String(now.id??""))}</span><div><p>${esc(now.question)}</p></div><div><span class="wait">봇에 묻는 중…</span></div></div>`);
 else if(!vis)F.insertAdjacentHTML("beforeend",`<div class="empty">${its.length?"아직 이 조건에 맞는 문항이 없어요.":st.running?"첫 답을 기다리는 중…":"여기에 질문 · 봇 답 · 판정이 한 줄씩 나와요."}</div>`);
 if(FEED.follow)F.scrollTop=F.scrollHeight;return c}
function liveDraw(st){LIVE=st;const m=st.meta||{},tot=m.total||0,run=!!st.running,its=st.items||[],c=feedDraw(st);
 const n=c.good+c.part+c.bad,done=its.filter(x=>fkind(x)!=="wait").length,cost=its.reduce((a,x)=>a+(x.costUsd||0),0);
 const phase=!st.outDir?"대기":run?(its.length<tot||!tot?"검사 중":done<tot?"채점 중":"마무리 중"):st.code===0?"완료":"멈춤";
 $("lvH").textContent=st.outDir||"실시간";
 $("lvP").innerHTML=st.outDir?`${esc(m.bot||"")} · ${tot}문항 · <span class="mono">${esc(m.questions||"")}</span> · 채점 ${esc(m.judge||"")}${cost?" · 비용 $"+cost.toFixed(4):""}`:"지금 돌고 있는 검사가 없어요. <a href=\\"#setup\\">새 검사</a>에서 시작하면 여기서 진행을 봐요.";
 $("pT").textContent=phase;$("pN").textContent=st.outDir?done+" / "+tot:"";$("pB").style.width=(tot?Math.min(100,done/tot*100):0)+"%";
 $("lv").classList.toggle("done",!run);$("pause").hidden=!run;$("lvGo").hidden=run||!st.hasResult;
 $("nDone").innerHTML=n+"<s>/"+tot+"</s>";$("nOk").textContent=c.good;$("nPart").textContent=c.part;$("nWrong").textContent=c.bad;$("nAvg").textContent=n?Math.round(c.good/n*100)+"%":"–";
 const bad=!run&&st.outDir&&st.code!==0;$("lvM").hidden=!bad;if(bad)$("lvM").textContent=(st.lines||[]).slice(-1)[0]||"중간에 멈췄어요";
 $("mdot").hidden=!run;$("sb1").textContent=run?phase+" · "+done+" / "+tot:"대기 · 결과 파일 읽음"}
async function liveView(){const api=window.pywebview&&window.pywebview.api;if(LIVE){liveDraw(LIVE);return}
 if(api)liveDraw(await api.check_status());else liveDraw({})}
$("lvF").addEventListener("click",e=>{const b=e.target.closest(".chip");if(b&&LIVE){FEED.filter=b.dataset.k;feedDraw(LIVE)}});
$("lvFol").addEventListener("change",e=>{FEED.follow=e.target.checked;if(FEED.follow)$("feed").scrollTop=$("feed").scrollHeight});
/* 위로 올리면 따라가기를 끄고, 맨 아래로 내리면 다시 켠다 */
$("feed").addEventListener("wheel",e=>{if(e.deltaY<0&&$("feed").scrollTop>0){FEED.follow=false;$("lvFol").checked=false}},{passive:true});
$("feed").addEventListener("scroll",()=>{const F=$("feed"),end=F.scrollHeight-F.scrollTop-F.clientHeight<4;if(end&&!FEED.follow&&F.scrollHeight>F.clientHeight){FEED.follow=true;$("lvFol").checked=true}else if(F.scrollHeight-F.scrollTop-F.clientHeight>80&&FEED.follow){FEED.follow=false;$("lvFol").checked=false}});
$("feed").addEventListener("click",e=>{const r=e.target.closest("[data-i]");if(r&&!String(getSelection()))r.classList.toggle("open")});
$("pause").addEventListener("click",async()=>{const api=window.pywebview&&window.pywebview.api;if(api)await api.stop_check()});
""",
)
rep(
    'if(key==="results")results();if(key==="setup")setupView()',
    'if(key==="results")results();if(key==="live")liveView();if(key==="setup")setupView()',
)
rep('const TODO=new Set(["live",', "const TODO=new Set([")
# 검사 시작을 누르면 실시간으로 가서 본다. 끝나도 저절로 넘어가지 않고 "결과 보기" 버튼만 띄운다 (12/18 조영동)
rep(
    ' RUNNING=true;setupFill();M.className="smsg";M.textContent="검사 중 · "+r.outDir;$("sLog").textContent="";\n const tick=async()=>{const st=await api.check_status();$("sLog").textContent=st.lines.join("\\n");',
    ' RUNNING=true;setupFill();M.className="smsg";M.textContent="검사 중 · "+r.outDir;$("sLog").textContent="";LIVE=null;location.hash="live";\n const tick=async()=>{const st=await api.check_status();$("sLog").textContent=st.lines.join("\\n");if(st.running||!st.hasResult)liveDraw(st);',
)
rep(
    ' · 결과로 가요";setTimeout(()=>{location.hash="results";route()},800)};',
    '";liveDraw(st)};',
)

# ── 직접 묻기 (#249): 고른 봇에 질문 하나를 실제로 보내고, 시험지에 같은 질문이 있으면 그 정답으로 m0 채점 (키 안 씀)
rep(
    "<p>질문을 직접 써 보세요. MARKER가 봇에 보내고 답을 바로 채점해요.</p>",
    "<p>질문을 직접 써 보세요. MARKER가 봇에 보내고, 시험지에 같은 질문이 있으면 그 정답으로 바로 채점해요 (m0 · 키 없이).</p>",
)
rep(
    '<span class="mono" style="color:var(--dim);font-size:12px">Ctrl+Enter로 보내기</span><button class="btn" type="submit">봇에게 묻기</button>',
    '<span class="askopt"><select id="askBot" class="mono" aria-label="봇"></select><span class="mono" style="color:var(--dim);font-size:12px">m0 · Ctrl+Enter로 보내기</span></span><button class="btn" type="submit" id="askGo">봇에게 묻기</button>',
)
rep_re(
    r"/\* ---- ask ---- \*/\n\{const AT=.*?\n(?=/\* ---- question sets)",
    """/* ---- 직접 묻기 (#249): window.pywebview.api.ask_bot → 봇 답 · (시험지에 있으면) m0 판정 ---- */
{let last=null,busy=false;const PGL2=n=>n+"쪽";
 const api=()=>window.pywebview&&window.pywebview.api;
 window.askView=()=>{const S=DATA&&DATA.setup,sel=$("askBot");
  if(S&&!sel.options.length)sel.innerHTML=S.bots.map((b,k)=>`<option value="${k}">${b.example?"예시 · ":""}${esc(b.name)} ${esc(b.version)}</option>`).join("")||'<option value="">봇 설정 없음</option>';
  const qs=(DATA&&DATA.questionSets||[])[0];
  $("sugg").setAttribute("role","group");$("sugg").setAttribute("aria-label","시험지의 앞 질문");$("sugg").innerHTML=qs?qs.rows.slice(0,3).map(r=>`<button type="button">${esc(r.text||"")}</button>`).join(""):"";
  $("askq").placeholder=qs&&qs.rows[0]?"예: "+(qs.rows[0].text||""):"봇에게 물을 질문을 적어 주세요";
  $("askGo").disabled=!api()||busy;$("askGo").title=api()?"":"marker ui 창에서만 돌아요"};
 $("sugg").addEventListener("click",e=>{const b=e.target.closest("button");if(b){$("askq").value=b.textContent;$("askf").requestSubmit()}});
 $("askq").addEventListener("keydown",e=>{if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)){e.preventDefault();$("askf").requestSubmit()}});
 const show=r=>{if(!r.ok){$("askout").innerHTML=`<p class="smsg bad">${esc(r.error)}</p>`;return}
  const src=r.sources||[],gp=(r.goldPages||[]).map(PGL2).join(", ");
  $("askout").innerHTML=`<div class="askres"><div class="dh"><span>${esc(r.question)}</span>${r.verdict?vtag(r.verdict):'<span class="tag v-none"><b class="bk">채점 안 함</b></span>'}</div><div class="db">
   <div><div class="blk"><div class="lb"><span>봇 답 · ${esc(r.bot)}</span><span>${r.latencyMs!=null?Math.round(r.latencyMs)+" ms":""}</span></div><p class="say">${esc(r.answer||"(빈 답)")}</p></div>
   <div class="blk"><div class="lb"><span>판정 이유</span></div><p class="why">${esc(r.reason||"")}</p></div>
   ${r.verdict?`<div class="blk"><div class="lb"><span>정답 · ${esc(r.questionId)}</span><span>${esc((r.goldSource?r.goldSource+" · ":"")+gp)}</span></div><p class="ev">${esc(r.gold||"문서에 없음. 없다고 답해야 함.")}</p></div>`:""}
   <div class="blk"><div class="lb"><span>봇이 댄 근거</span><span>${src.length}개</span></div>${src.length?src.map(x=>`<p class="ev"><span class="mono" style="color:var(--mute);font-size:12px">${esc((x.source||"")+(x.page!=null?" · "+PGL2(x.page):""))}</span><br>${esc(x.text||"")}</p>`).join(""):'<p class="ev none">근거를 주지 않았어요.</p>'}</div></div></div>
   <div class="acts"><button type="button" class="tbtn" id="askRe">다시 묻기</button><button type="button" class="tbtn" disabled title="준비 중">시험지에 추가 (준비 중)</button><span class="mono" style="color:var(--dim);font-size:12px;margin-left:auto">${r.verdict?esc((TYK[r.type]||r.type||"")+" · m0 · "+r.setPath):"정답 없음"}</span></div></div>`};
 const go=async()=>{const q=$("askq").value.trim();if(!q||busy||!api())return;busy=true;window.askView();
  $("askout").innerHTML='<p class="note">봇에게 묻는 중…</p>';
  try{last=await api().ask_bot({bot:$("askBot").value,question:q});show(last)}finally{busy=false;window.askView()}};
 $("askf").addEventListener("submit",e=>{e.preventDefault();go()});
 $("askout").addEventListener("click",e=>{if(e.target.id==="askRe")go()});
 addEventListener("pywebviewready",()=>window.askView());}
""",
)
rep('const TODO=new Set(["docs","ask"]);', 'const TODO=new Set(["docs"]);')
rep(
    'if(key==="questions"&&window.drawQS)drawQS()}',
    'if(key==="questions"&&window.drawQS)drawQS();if(key==="ask"&&window.askView)askView()}',
)
rep(
    "</style>",
    """.askopt{display:flex;align-items:center;gap:10px}.askbar select{appearance:none;-webkit-appearance:none;background:var(--bg);border:1px solid var(--hair);color:var(--ink);height:30px;padding:0 28px 0 10px;font-size:12px;border-radius:6px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%239a9a95' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 9px center;background-size:12px}
.askbar select:focus-visible{outline:1px solid rgba(198,244,50,.5)}#askGo[disabled]{opacity:.45;cursor:not-allowed}.askres .blk+.blk{margin-top:14px}
</style>""",
)

# ── 화면을 옮기는 버튼 (12/18 조영동): 누르기 전에 어디로 가는지 보이게. 이름에 갈 화면 + →, 거르기 칩과 다른 모양,
# 자리는 제목 줄 오른쪽 끝(또는 줄 맨 끝). 줄 전체를 누르면 넘어가던 검사 목록은 "결과 보기 →"만 눌리게
rep(
    '<div><h1 id="qsT"></h1><p id="qsP"></p></div></div>',
    '<div><h1 id="qsT"></h1><p id="qsP"></p></div><div class="acts"><button class="btn" type="button" id="qsUse" hidden>새 검사에서 열기 →</button></div></div>',
)
rep(
    '<a class="btn" href="#setup">+ 새 검사</a>',
    '<a class="btn" href="#setup">새 검사 만들기 →</a>',
)
rep(
    '<th class="r">파일 시각</th></tr>',
    '<th class="r">파일 시각</th><th></th></tr>',
)
rep(
    '${esc(r.modified||"")}</td></tr>`',
    '${esc(r.modified||"")}</td><td class="r"><button type="button" class="go" aria-label="${esc(r.name)} 결과 보기">결과 보기 →</button></td></tr>`',
)
rep("줄을 누르면 결과가 열려요. ", "")
rep(
    "</style>",
    """.tbl tbody tr{cursor:default}.qtab td:first-child{white-space:nowrap}.ph1 .acts .btn{white-space:nowrap}
.go{all:unset;cursor:pointer;white-space:nowrap;color:var(--ink);font-size:13px;text-decoration:underline;text-decoration-color:var(--hair2);text-underline-offset:4px}.go:hover{text-decoration-color:var(--lime)}.go:focus-visible{outline:2px solid var(--lime);outline-offset:3px}
</style>""",
)

# ── 비교 보는 법 (12/18 조영동)
rep(
    '<div class="fair" id="fair"></div>',
    '<p class="cmpH">같은 시험지로 돌린 결과 두 개를 고르면 문항마다 좋아졌는지 나빠졌는지 보여요. "질문마다 보기"의 번호를 누르면 이전 답과 이후 답이 나란히 나와요.</p><div class="fair" id="fair"></div>',
)
rep(
    '$("cA").addEventListener("change",()=>',
    '$("qd").addEventListener("click",e=>{const b=e.target.closest("[data-a]");if(!b)return;$("cA").value=b.dataset.a;cmpAfter(+b.dataset.b);CQ=0;compareDraw()});$("cA").addEventListener("change",()=>',
)
rep(
    '<div class="phd" style="margin-top:34px"><h2>질문마다 보기</h2>',
    '<div class="phd" id="qgH" style="margin-top:34px"><h2>질문마다 보기</h2>',
)
rep(
    '<div class="key"><em class="b">좋아짐</em><em class="w">나빠짐</em><em>같음</em></div>',
    '<div class="key"><em class="b">좋아짐</em><em class="w">나빠짐</em><em class="g">그대로 정답</em><em class="sb">그대로 오답</em><em>그대로 부분 · 판정 실패</em></div>',
)
rep(
    "</style>",
    """.qgrid button.g,.key em.g::before{background:color-mix(in srgb,var(--ink) 11%,transparent)}.qgrid button.sb,.key em.sb::before{border-color:rgba(242,107,107,.55)}.qgrid button.g,.qgrid button.sb{color:var(--mute)}.phd .key{flex-wrap:wrap}.key em{white-space:nowrap}.key em::before{flex:none}
.cmpH{margin:12px 0 0;font-size:13px;color:var(--mute)}.side2>.cmpE{grid-column:1/-1;display:flex;flex-direction:column;align-items:flex-start;gap:10px;padding:18px 20px}.cmpE p{margin:0;color:var(--mute);line-height:1.5}.cmpE .tbtn{color:var(--ink)}
</style>""",
)

# ── 문서: data/ 아래 PDF를 쪽마다 읽어 글 · OCR 필요 · 근거 문항을 보여 준다. 시안의 조각(chunk) 예시는 쓰지 않는다
rep('const TODO=new Set(["docs"]);', "const TODO=new Set([]);")
rep(
    'if(key==="ask"&&window.askView)askView()}',
    'if(key==="ask"&&window.askView)askView();if(key==="docs"&&window.drawDocs)drawDocs()}',
)
rep(
    '<div class="acts"><button class="tbtn" type="button" id="dcAdd"></button></div></div>',
    '</div><p class="dcmsg" id="dcNone" hidden>문서가 없어요. 이 폴더의 data/ 아래에 PDF를 넣고 창을 다시 열어 주세요.</p><div id="dcBody">',
)
rep(
    '<ul class="dlist" id="dcList"></ul>',
    '<input type="search" id="dcn" class="dcsearch" placeholder="문서 이름으로 찾기" aria-label="문서 이름으로 찾기" hidden><ul class="dlist" id="dcList"></ul><p class="m" id="dcMore"></p><h2 id="dcName"></h2>',
)
rep(
    '<aside class="detail" id="chunkD"></aside></div>',
    '<aside class="detail" id="chunkD"></aside></div></div>',
)
rep_re(
    r' /\* documents: chunks taken from the sample evidence \*/\n.*?\n \$\("dcq"\)\.addEventListener\("input",[^\n]*\n',
    r""" /* 문서: DATA.documents = data/ 아래 PDF 이름. 쪽 글 · OCR 표시는 창이 read_document로 하나씩 읽는다 */
 const DOCS=()=>(DATA&&DATA.documents)||[],DR={},DSHOW=20;let dsel=null,dpg=null,dq="",dname="",dbusy=false;
 const dnorm=s=>String(s||"").normalize("NFC").split(/[\\/]/).pop().replace(/\.pdf$/i,"").replace(/\s+/g," ").trim().toLowerCase();
 const dhit=(d,src)=>{const a=dnorm(d.name),b=dnorm(src);return!!b&&(a===b||a.startsWith(b+" "))};
 /* 이 문서를 근거로 쓴 문항: 최근 결과 먼저, 아직 안 돌린 시험지 문항은 그다음. 같은 문항은 한 번만 */
 function duse(d){const out=[],seen=new Set(),add=(id,q,o)=>{const k=id+"\n"+q;if(seen.has(k))return;seen.add(k);out.push({id,q,...o})};
  DATA.runs.forEach((r,k)=>r.items.forEach((it,i)=>{const gold=dhit(d,it.goldSource)?(it.goldPages||[]).map(Number):[],bot=(it.sources||[]).filter(s=>dhit(d,s.source)).map(s=>Number(s.page));
   if(gold.length||bot.length)add(String(it.id),it.question||"",{gold,bot,run:k,i,verdict:it.verdict,name:r.name})}));
  QS().forEach((s,k)=>s.rows.forEach(r=>{if(dhit(d,r.source))add(r.id,r.text||"",{gold:(r.pages||[]).map(Number),bot:[],set:k,name:s.name})}));return out}
 $("dcT").textContent="문서";$("dcP").textContent="정답의 근거가 되는 문서예요. data/ 아래 PDF를 쪽마다 읽어서, 글자를 못 읽는 쪽과 그 쪽을 근거로 쓴 문항을 보여 줘요.";
 $("dcq").placeholder="이 문서에서 글자 찾기";$("dcq").setAttribute("aria-label","이 문서에서 글자 찾기");$("dcn").addEventListener("input",e=>{dname=e.target.value;drawDocs()});
 const dvis=()=>{const q=dnorm(dname);return DOCS().map(d=>({d,u:duse(d).length})).filter(x=>!q||dnorm(x.d.name).includes(q)).sort((a,b)=>b.u-a.u).slice(0,DSHOW)};
 const dst=r=>{if(!r)return'<span class="st">읽기 전</span>';if(r.error)return`<span class="st fail">읽기 실패</span> <span class="m">${esc(r.error)}</span>`;const o=r.pages.filter(p=>p.ocr).map(p=>p.page);return o.length===r.pages.length?'<span class="ocr">OCR 필요 · 모든 쪽</span>':o.length?`<span class="st okk">읽기 완료</span><span class="ocr">OCR 필요 · ${o.slice(0,5).join(", ")}쪽${o.length>5?" 외 "+(o.length-5):""}</span>`:'<span class="st okk">읽기 완료</span>'};
 async function dload(){const api=window.pywebview&&window.pywebview.api;if(dbusy||!api)return;dbusy=true;
  try{for(;;){if($("v-docs").hidden)break;const sel=DOCS().find(d=>d.path===dsel),n=sel&&!DR[dsel]?sel:(dvis().find(x=>!DR[x.d.path])||{}).d;if(!n)break;
   try{DR[n.path]=await api.read_document(n.path)}catch(e){DR[n.path]={error:"읽지 못했어요"}}drawDocs(true)}}finally{dbusy=false}}
 window.addEventListener("pywebviewready",()=>{if(!$("v-docs").hidden)drawDocs()});
 window.drawDocs=again=>{const all=DOCS(),vis=dvis(),has=all.length>0;$("dcBody").hidden=!has;$("dcNone").hidden=has;if(!has)return;
  if(!dsel||!all.some(d=>d.path===dsel))dsel=(vis[0]||{d:all[0]}).d.path;
  const done=Object.values(DR).filter(r=>r.pages),pgs=done.flatMap(r=>r.pages);
  $("dcMini").innerHTML=[[all.length,"문서"],[pgs.length,"읽은 쪽"],[pgs.filter(p=>p.ocr).length,"OCR이 필요한 쪽"]].map(([b,l])=>`<div><b>${b}</b><span>${l}</span></div>`).join("");
  $("dcn").hidden=all.length<=DSHOW;$("dcMore").textContent=all.length>DSHOW?`${all.length}개 중 ${vis.length}개를 보여요. 문항이 근거로 쓴 문서가 먼저 나와요.`:"";
  $("dcList").innerHTML=vis.map(({d,u})=>{const r=DR[d.path];return`<li><button type="button" data-p="${esc(d.path)}" aria-pressed="${d.path===dsel}"><span>${esc(d.name)}</span><span class="m">${r&&r.pages?r.pages.length+"쪽":""}</span><span class="m">근거 문항 ${u}</span><span>${dst(r)}</span></button></li>`}).join("")||'<li class="m">이름이 맞는 문서가 없어요.</li>';
  const d=all.find(x=>x.path===dsel),r=DR[dsel];$("dcName").textContent=d.name;
  if(!r||r.error){$("chunks").innerHTML=`<p class="dcmsg">${r?esc(r.error)+". 다른 프로그램에서 열리는 파일인지 확인해 주세요.":window.pywebview?"읽는 중이에요.":"쪽 미리보기는 marker ui 창에서 볼 수 있어요."}</p>`;$("chunkD").hidden=true;if(!r)dload();return}
  const use=duse(d),on=p=>use.filter(x=>x.gold.includes(p)||x.bot.includes(p));
  if(!r.pages.some(p=>p.page===dpg))dpg=(r.pages.find(p=>on(p.page).length)||r.pages[0]||{}).page;
  const ql=dq.trim().toLowerCase(),ps=r.pages.filter(p=>!ql||p.text.toLowerCase().includes(ql)),top=$("chunks").scrollTop;
  $("chunks").innerHTML=ps.map(p=>{const n=on(p.page).length,at=ql?Math.max(0,p.text.toLowerCase().indexOf(ql)-20):0;return`<button type="button" class="chunk" data-c="${p.page}" aria-pressed="${p.page===dpg}"><span class="id">${p.page}쪽${p.ocr?'<span class="ocr">OCR 필요</span>':""}</span><span class="tx">${esc(p.text.slice(at,at+160).replace(/\s+/g," "))||"(읽은 글자 없음)"}</span><span class="u">${n?"문항 "+n:""}</span></button>`}).join("")||'<p class="dcmsg">찾는 글자가 있는 쪽이 없어요.</p>';$("chunks").scrollTop=top;
  const p=r.pages.find(x=>x.page===dpg);$("chunkD").hidden=!p;if(p){const us=on(p.page);
  $("chunkD").innerHTML=`<div class="dh"><span>${p.page}쪽${p.ocr?'<span class="ocr">OCR 필요</span>':""}</span><button type="button" class="tbtn" disabled>쪽 그림 (준비 중)</button></div><div class="db"><div class="blk"><div class="lb"><span>MARKER가 읽은 글</span></div>${p.ocr?`<p class="note" style="color:var(--amber)">${esc(p.why.join(", "))}. 글자가 빠졌을 수 있어요. OCR(그림에서 글자 읽기)은 준비 중이에요.</p>`:""}<div class="dctext" tabindex="0">${esc(p.text)||"(읽은 글자 없음)"}</div></div>
   <div class="blk"><div class="lb"><span>이 쪽을 근거로 쓴 문항</span><span>${us.length}</span></div>${us.length?`<div class="dcuse">${us.map(x=>`<div><p><span class="mono">${esc(x.id)}</span> ${esc(x.q)}</p><div>${x.run!=null?ctag(x.verdict):'<span class="m">아직 안 돌림</span>'}<span class="m">${x.gold.includes(p.page)?"정답 근거":"봇이 참고한 쪽"} · ${esc(x.name)}</span><button type="button" class="go" ${x.run!=null?`data-r="${x.run}" data-i="${x.i}">결과에서 보기`:`data-s="${x.set}">시험지에서 보기`} →</button></div></div>`).join("")}</div>`:'<p class="m">없어요.</p>'}</div></div>`}
  if(!again)dload()};
 $("dcList").addEventListener("click",e=>{const b=e.target.closest("[data-p]");if(b&&b.dataset.p!==dsel){dsel=b.dataset.p;dpg=null;dq=$("dcq").value="";$("chunks").scrollTop=0;drawDocs()}});
 $("chunks").addEventListener("click",e=>{const b=e.target.closest(".chunk");if(b){dpg=+b.dataset.c;drawDocs()}});
 $("chunkD").addEventListener("click",e=>{const b=e.target.closest(".go");if(!b)return;if(b.dataset.s){cs=+b.dataset.s;qf="all";location.hash="questions"}else{loadRun(+b.dataset.r);R.jump=+b.dataset.i;R.page=Math.floor(R.jump/10);location.hash="results"}});
 $("dcq").addEventListener("input",e=>{dq=e.target.value;drawDocs()});}
""",
)
rep(
    "</style>",
    """.dlist li{display:block;padding:0}.dlist li.m{padding:12px}.dlist button{all:unset;box-sizing:border-box;width:100%;cursor:pointer;display:grid;grid-template-columns:minmax(0,1.4fr) 70px 110px minmax(0,1.6fr);gap:16px;align-items:center;padding:11px 12px;font-size:13.5px}.dlist button:hover{background:var(--bg2)}.dlist button[aria-pressed=true],.chunk[aria-pressed=true]{background:var(--bg3)}.dlist button:focus-visible,.chunk:focus-visible{outline:2px solid var(--lime);outline-offset:-2px}
#v-docs .chunk .id,#v-docs .chunk .u,#v-docs .ocr{font-family:"Pretendard Variable",system-ui,sans-serif}#v-docs .m{color:var(--mute);font-size:12.5px}#dcMore{margin:8px 0 0}#dcn{margin:18px 0 0;max-width:420px}#v-docs h2{margin:34px 0 0}.dcgrid{margin-top:12px}#chunks{max-height:60vh;overflow:auto}.chunk{grid-template-columns:130px minmax(0,1fr) 60px}.dcmsg{margin:0;padding:16px 12px;color:var(--mute);font-size:13.5px}
.dctext{white-space:pre-wrap;overflow-wrap:anywhere;max-height:44vh;overflow:auto;font-size:13.5px;line-height:1.65}.dcuse>div{padding:10px 0;border-top:1px solid var(--hair)}.dcuse>div:first-child{border-top:0}.dcuse p{margin:0 0 6px;font-size:13.5px}.dcuse p .mono{color:var(--mute)}.dcuse>div>div{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center}.dcuse .go{margin-left:auto}
</style>""",
)

# ── 결과 문항 줄 (12/18 조영동): 짧게 접고, 누르면 그 자리에서 펼친다. 같은 내용을 두 번 보여 주던 오른쪽 상세 칸은 뺀다
rep(
    " const shown=()=>p.shown();\n",
    r""" const shown=()=>p.shown();
 /* 결과 문항 줄: 접으면 봇 답 2줄 · 정답 1줄(틀렸을 때) · 이유 1줄, 펼치면 전부 + 봇 근거 */
 const cell=(l,c,t)=>t?`<p class="cl ${c}"><span class="fl">${l}</span>${esc(t)}</p>`:"";
 function rowHTML(i,open){const d=D[i],it=IT[i]||{},x=xo(i),k=bucket(d[2]),bad=k==="bad"||k==="part",where=[it.goldSource,(it.goldPages||[]).length?it.goldPages.join(", ")+"쪽":""].filter(Boolean).join(" · "),src=it.sources||[];
  return`<div class="ri ${d[2]?k:"fail"}${open?" open":""}" data-i="${i}"><span class="id">${qid(i)}</span><div class="rb"><button type="button" class="rq" aria-expanded="${!!open}"><span class="cl q">${esc(d[0])}</span></button><p class="rs">${esc([TYK[d[1]]||d[1],it.bot].filter(Boolean).join(" · "))}${warnTag(i)}</p>
   ${cell("봇 답","a",d[6])}${bad||open?cell("정답","g"+(bad?"":" ro"),d[7]||(d[1]==="trap"?"문서에 없음. 없다고 답해야 함.":"정답 칸이 비어 있어요.")):""}${cell("이유","y",d[8])}
   ${open?`<div class="rx">${where?`<p><span class="fl">정답 쪽</span>${esc(where)}</p>`:""}<p><span class="fl">봇 근거</span>${src.length?"":"봇이 근거를 주지 않았어요."}</p>${src.map(z=>`<div class="rsrc"><b>${esc([z.source||"문서 이름 없음",z.page!=null?z.page+"쪽":""].filter(Boolean).join(" · "))}</b>${z.text?`<span>${esc(z.text)}</span>`:""}</div>`).join("")}${x.miss?`<p><span class="fl">빠진 내용</span>${esc(x.miss.join(" / "))}</p>`:""}${x.warn?`<p><span class="fl">주의</span>${x.warn.map(w=>`${WN[w[0]]?esc(WN[w[0]])+" ":""}<code>${esc(w[0])}</code>${w[1]?" "+esc(w[1]):""}`).join(" / ")}</p>`:""}</div>`:""}<span class="more"${open?"":" hidden"}>${open?"접기 ▴":"더 보기 ▾"}</span></div>
   <div class="rt">${ctag(d[2])}<span>누가 봄 · ${esc(JK[d[4]]||d[4])}</span>${H[i]?`<span>사람 라벨 ${hcell(i)}</span>`:""}</div></div>`}
 /* "더 보기"는 정말 잘린 줄에만 */
 const clip=()=>$(p.rows).querySelectorAll(".ri:not(.open)").forEach(el=>{el.querySelector(".more").hidden=![...el.querySelectorAll(".cl")].some(c=>c.scrollHeight>c.clientHeight+1)});
 new ResizeObserver(clip).observe($(p.rows));document.fonts&&document.fonts.ready.then(clip);
 s.open=new Set();
""",
)
rep_re(
    r'cut\.map\(i=>\{const d=D\[i\];return`<button class="row.*?</button>`\}\)\.join\(""\)',
    'cut.map(i=>rowHTML(i,s.open.has(i)||s.jump===i)).join("")',
)
rep_re(
    r"  const d=D\[s\.sel\];\n  if\(!d\|\|s\.sel>=n\).*?</details></div>`\};\n",
    r"""  if(s.jump!=null){s.open.add(s.jump);$(p.rows).querySelector(`[data-i="${s.jump}"]`)?.scrollIntoView({block:"center"});s.jump=null}clip()};
""",
)
rep_re(
    r' \$\(p\.rows\)\.addEventListener\("click",[^\n]*\n \$\(p\.rows\)\.addEventListener\("keydown",[^\n]*\n',
    r""" $(p.rows).addEventListener("click",e=>{const el=e.target.closest(".ri");if(!el||(String(getSelection())&&!e.target.closest(".rq")))return;const i=+el.dataset.i,foc=el.contains(document.activeElement);s.open.has(i)?s.open.delete(i):s.open.add(i);el.outerHTML=rowHTML(i,s.open.has(i));clip();if(foc)$(p.rows).querySelector(`[data-i="${i}"] .rq`).focus({preventScroll:true})});
 $(p.rows).addEventListener("keydown",e=>{if(e.key!=="ArrowDown"&&e.key!=="ArrowUp")return;const l=[...$(p.rows).querySelectorAll(".rq")],n=l[l.indexOf(document.activeElement)+(e.key==="ArrowDown"?1:-1)];if(n){e.preventDefault();n.focus()}});
""",
)
rep_re(
    r" R\.sel=Math\.max\(0,IT\.findIndex[^\n]*\n",
    ' R.open.clear();R.jump=null;R.filter="all";R.page=0}\n',
)
rep(
    '<div class="lh"><span>ID</span><span>질문</span><span>판정</span><span>사람 라벨</span><span>채점</span></div><div class="rows" id="rowsR" role="listbox" aria-label="Verdicts"></div>',
    '<div class="rows" id="rowsR" aria-label="답 하나씩 보기"></div>',
)
rep('<aside class="panel detail" id="detR" aria-live="polite"></aside>', "")
rep(
    "</style>",
    """#v-results .grid2{grid-template-columns:minmax(0,1fr)}#rowsR{min-height:0;border-top:1px solid var(--hair)}
.ri{display:grid;grid-template-columns:64px minmax(0,1fr) 168px;gap:14px;padding:13px 10px;border-bottom:1px solid var(--hair);cursor:pointer}.ri:hover{background:var(--bg2)}.ri.bad{box-shadow:inset 2px 0 0 var(--red)}.ri.part{box-shadow:inset 2px 0 0 var(--amber)}
.ri .id{font:12px/1.8 "JetBrains Mono",monospace;color:var(--mute);overflow-wrap:anywhere}.rb{min-width:0;max-width:110ch;overflow-wrap:anywhere;line-height:1.55}.rb p{margin:0}.rq{all:unset;cursor:pointer;display:block;max-width:100%;border-radius:3px}.rq:focus-visible{outline:2px solid var(--lime);outline-offset:3px}
.rb .rs{font-size:12px;color:var(--dim);margin:1px 0 5px}.rs .warn{margin-left:6px}.rb .a,.rb .g,.rb .y,.rx p{padding-left:56px}.rb .fl{display:inline-block;width:56px;margin-left:-56px;color:var(--dim);font-size:12px}.rb .a,.rb .g,.rb .y,.rx{font-size:13.5px;color:var(--mute);margin-top:3px}.ri.open .a,.ri.open .g,.ri.open .y{color:var(--ink);white-space:pre-wrap}
.ri:not(.open) .cl{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:1;overflow:hidden}.ri:not(.open) .q,.ri:not(.open) .a{-webkit-line-clamp:2}
.rx{display:grid;gap:4px}.rsrc{margin-left:56px;padding:8px 10px;border:1px solid var(--hair);border-radius:6px;display:grid;gap:3px}.rsrc b{font-weight:500;color:var(--ink)}.more{display:inline-block;margin-top:5px;font-size:12px;color:var(--mute)}.ri:hover .more{color:var(--ink)}
.rt{width:168px;display:flex;flex-direction:column;align-items:flex-start;gap:4px;font-size:12px;color:var(--dim)}.rt .tag{max-width:100%}
</style>""",
)

# ── 옵션 창 (12/18 조영동): 시안의 지어낸 값(키 설정됨, 연결됨 412ms, 최신 버전 …)을 뺀다.
# 바꿀 수 있는 것은 테마 · 글꼴 크기 · 밀도. 나머지는 실제 값을 글로 보이고, 없는 기능은 "준비 중"
rep_re(
    r' \{id:"models",n:.*?\n const DEF=[^\n]*\n',
    r""" {id:"models",n:{en:"Models",ko:"모델"},g:[
  [{en:"LLM",ko:"LLM"},[
   [{en:"Judge model",ko:"채점 모델"},val("OpenAI "+SU.model+" · effort "+SU.effort),{en:"Picking another provider or model is coming soon.",ko:"다른 회사 · 모델 고르기는 준비 중이에요."}],
   [{en:"API key",ko:"API 키"},KY.OPENAI_API_KEY?`<span class="ok">${T({en:"Set ✓",ko:"설정됨 ✓"})}</span>`:val(T({en:"Not set",ko:"없음"})),{en:"Write OPENAI_API_KEY in the .env file of this folder, then reopen the window. The value is never shown here.",ko:"이 폴더의 .env 파일에 OPENAI_API_KEY로 적고 창을 다시 열어 주세요. 값은 여기에 안 보여요."}],
   [{en:"Connection test",ko:"연결 테스트"},soon,null],
   [{en:"VLM key",ko:"그림 읽는 AI 키 (VLM)"},soon,{en:"For documents with many images or tables.",ko:"그림이나 표가 많은 문서를 읽을 때 쓸 키예요."}],
   [{en:"Jev key",ko:"Jev 키"},soon,{en:"A small judge model. It will look before the LLM from m6.",ko:"작은 채점 모델이에요. m6부터 LLM보다 먼저 볼 예정이에요."}]]],
  [{en:"Judge",ko:"채점"},[
   [{en:"Default judge",ko:"기본 채점"},val(SU.defaultJudge+" · "+((SU.judges||[]).find(j=>j.name===SU.defaultJudge)||{}).label),{en:"You can pick another one in New check.",ko:"새 검사 화면에서 검사마다 바꿀 수 있어요."}]]]]},
 {id:"run",n:{en:"Run defaults",ko:"실행 기본값"},g:[
  [null,[
   [{en:"Timeout",ko:"응답 대기"},val(T({en:"Set in each bot file (timeout_sec)",ko:"봇 파일마다 따로 (timeout_sec)"})),null],
   [{en:"Parallel questions",ko:"동시 실행 수"},soon,{en:"Questions are asked one at a time for now.",ko:"지금은 질문을 하나씩 차례로 물어요."}],
   [{en:"Retries",ko:"재시도"},val(T({en:"Up to 3 tries, or max_attempts in the bot file",ko:"3번까지, 봇 파일의 max_attempts로 바꿈"})),null],
   [{en:"Budget per check",ko:"검사당 예산"},soon,{en:"There is no automatic stop yet.",ko:"아직은 비용이 커져도 저절로 멈추지 않아요."}]]]]},
 {id:"data",n:{en:"Data",ko:"데이터"},g:[
  [null,[
   [{en:"Runs folder",ko:"결과 폴더"},val(AB.runs),{en:"Each check is saved as a folder here. Nothing is deleted automatically.",ko:"검사 하나가 여기 폴더 하나로 저장돼요. 저절로 지우지 않아요."}]]],
  [{en:"Reading documents",ko:"문서 읽기"},[
   [{en:"PDF reader",ko:"PDF 읽기"},val(AB.pdf==="pymupdf"?"PyMuPDF · AGPL":"pypdf · BSD"),{en:"PyMuPDF is used when it is installed, pypdf otherwise.",ko:"PyMuPDF가 깔려 있으면 PyMuPDF, 없으면 pypdf로 읽어요."}],
   [{en:"Scanned pages",ko:"스캔된 쪽"},val(T({en:"Marked in Documents",ko:"문서 화면에 OCR 필요로 표시"})),{en:"OCR itself is not built in yet.",ko:"OCR 자체는 아직 없어요."}]]]]},
 {id:"privacy",n:{en:"Privacy",ko:"개인정보"},g:[
  [null,[
   [{en:"Where data goes",ko:"데이터 위치"},`<span>${T({en:"Documents and results stay on this machine. Questions go to the bot you test. With m1 or m2, the text being judged also goes to OpenAI.",ko:"문서와 결과는 이 PC에만 남아요. 질문은 검사할 봇으로 가고, m1 · m2로 채점하면 채점할 글이 OpenAI로도 가요."})}</span>`,null],
   [{en:"De-identify",ko:"개인정보 가리기"},soon,{en:"Text is sent as it is for now. Do not use documents or questions with personal data.",ko:"지금은 가리지 않고 그대로 보내요. 개인정보가 든 문서나 질문은 쓰지 마세요."}],
   [{en:"Logs",ko:"기록"},val(T({en:"Question and answer text is kept in the runs folder",ko:"질문과 답 원문이 결과 폴더에 남아요"})),null]]]]},
 {id:"notify",n:{en:"Notifications",ko:"알림"},g:[
  [null,[[{en:"When a check ends",ko:"검사가 끝나면"},soon,{en:"System notification and sound.",ko:"시스템 알림과 소리예요."}]]]]},
 {id:"keymap",n:{en:"Keymap",ko:"단축키"},g:[
  [null,[[{en:"Shortcuts",ko:"단축키"},`<table class="keys">${[[{en:"New check",ko:"새 검사 열기"},"Ctrl+N"],[{en:"Fold or unfold the menu",ko:"메뉴 접기 · 펴기"},"Ctrl+B"],[{en:"Options",ko:"옵션 열기"},"Ctrl+,"],[{en:"Close options",ko:"옵션 닫기"},"Esc"],[{en:"Next or previous question (Results)",ko:"다음 · 이전 문항 (결과)"},"↓ ↑"],[{en:"Open or close a question (Results)",ko:"문항 펼치기 · 접기 (결과)"},"Enter"],[{en:"Send the question (Ask)",ko:"질문 보내기 (직접 묻기)"},"Ctrl+Enter"],[{en:"Fill in the suggested path (New check)",ko:"예상 경로 채우기 (새 검사)"},"Tab"]].map(r=>`<tr><td>${T(r[0])}</td><td><kbd>${r[1]}</kbd></td></tr>`).join("")}${[{en:"Pause or resume",ko:"일시정지 · 계속"},{en:"Re-judge",ko:"다시 채점"}].map(r=>`<tr><td>${T(r)}</td><td>${soon}</td></tr>`).join("")}</table>`,null]]]]},
 {id:"about",n:{en:"About",ko:"정보"},g:[
  [null,[
   [{en:"Version",ko:"버전"},val("MARKER "+AB.version+" · Python "+AB.python),null],
   [{en:"This window",ko:"이 창"},val(location.host),{en:"Opens only on this computer.",ko:"이 컴퓨터 안에서만 열려요."}],
   [{en:"Updates",ko:"업데이트"},soon,null]]]]}];
 const DEF={lang:LANG,theme:"dark",font:"14",compact:false};
""",
)
rep(
    ' const S=[\n {id:"appearance"',
    """ const SU=(DATA&&DATA.setup)||{},KY=(DATA&&DATA.keys)||{},AB=(DATA&&DATA.about)||{},val=x=>`<span class="oval">${esc(x??"")}</span>`,soon=val(T({en:"Coming soon",ko:"준비 중"}));
 const S=[
 {id:"appearance\"""",
)
rep(
    '[["en",{en:"English",ko:"English"}],["ko",{en:"한국어",ko:"한국어"}]]),{en:"Menus, labels and generated questions. The window reloads.",ko:"메뉴, 글씨, 자동 생성 질문의 언어예요. 창이 다시 열려요."}',
    '[["en",{en:"English",ko:"English"}],["ko",{en:"한국어",ko:"한국어"}]]).replace(\'data-v="en"\',\'data-v="en" disabled\'),{en:"The English screens are coming soon.",ko:"영어 화면은 준비 중이에요."}',
)
rep(
    'try{Object.assign(saved,JSON.parse(localStorage.getItem("marker-opts")||"{}"));saved.lang=LANG;if(!["m0","m1","m2"].includes(saved.judge))saved.judge="m2"}catch(_){}',
    "Object.assign(saved,(DATA&&DATA.look)||{});",
)
rep(
    'try{localStorage.setItem("marker-opts",JSON.stringify(saved));localStorage.setItem("marker-onboarded","1")}catch(_){}applyLook(saved);\n  if(saved.lang!==LANG){location.href=(saved.lang==="ko"?"ko.html":"index.html")+location.search+location.hash;return true}return false};',
    "applyLook(saved);const api=window.pywebview&&window.pywebview.api;if(api)api.save_look(saved);return false};",
)
rep(
    'document.body.style.fontSize=v.font+"px";',
    'r.style.setProperty("--fz",v.font/14);',
)
rep_re(r'\n  if\(e\.target\.id==="oTest"\).*?600\)\}\}\);', "});")
rep(
    '$("optReset").addEventListener("click",()=>{try{localStorage.removeItem("marker-onboarded")}catch(_){}open(true)});',
    '$("optReset").hidden=$("oHelp").hidden=true;',
)
rep(
    'opt.addEventListener("keydown",e=>{if(e.key==="Escape"&&!first)close()});\n addEventListener("keydown",e=>{if(e.ctrlKey&&e.key===","){e.preventDefault();open(false)}});',
    """/* e.code로 본다: 한글 입력 중이면 e.key가 "ㅠ"처럼 올 수 있다 */
 addEventListener("keydown",e=>{const mod=(e.ctrlKey||e.metaKey)&&!e.altKey&&!e.shiftKey;
  if(e.key==="Escape"&&!opt.hidden){close();$("optOpen").focus();return}
  if(mod&&(e.code==="Comma"||e.key===",")){e.preventDefault();if(opt.hidden)open(false);return}
  if(e.code==="F5"||((e.ctrlKey||e.metaKey)&&e.code==="KeyR")){e.preventDefault();return} /* 새로 고치면 방금 끝난 검사가 화면에서 사라진다 */
  if(!opt.hidden)return;
  if(mod&&e.code==="KeyN"){e.preventDefault();location.hash="setup";return}
  if((e.key==="ArrowDown"||e.key==="ArrowUp")&&!$("v-results").hidden&&(document.activeElement===document.body||document.activeElement.matches(".menu a"))){const f=document.querySelector("#rowsR .rq");if(f){e.preventDefault();f.focus()}}});""",
)
rep_re(
    r" applyLook\(saved\);let ob=null;[^\n]*\n if\(!ob&&!EMBED\)open\(true\);\}",
    " applyLook(saved);}",
)
rep(
    'if(e.ctrlKey&&(e.key==="b"||e.key==="B")){',
    'if((e.ctrlKey||e.metaKey)&&e.code==="KeyB"&&$("opt").hidden){',
)
rep(
    '<div>프로젝트 <b class="mono">~/marker</b></div>',
    '<div>폴더 <b class="mono" id="mDir"></b></div>',
)
rep(
    "<span>Python 3.12 (uv)</span><span>v0.1.0</span></div>",
    '<span id="sbV"></span></div>',
)
rep(
    '$("sbE").textContent="marker ui "+location.host;',
    '$("sbE").textContent="marker ui "+location.host;$("sbV").textContent="v"+DATA.about.version;$("mDir").textContent=DATA.about.folder;$("mDir").title=DATA.about.base;',
)
rep(
    "</style>",
    """.wrap,.menu{zoom:var(--fz,1)}
.dlg{overflow:hidden;border-color:#4b4f49;box-shadow:0 16px 48px rgba(0,0,0,.6)}:root[data-theme=darkplus] .dlg{border-color:#555}:root[data-theme=light] .dlg{border-color:#a5a39b;box-shadow:0 16px 48px rgba(0,0,0,.3)}.app .scrim{inset:0}.app.framed .scrim{top:38px}
.sugg{align-items:center}.oval{overflow-wrap:anywhere;color:var(--mute)}.seg button[disabled]{opacity:.45;cursor:not-allowed}.side .foot .mono{overflow-wrap:anywhere}
</style>""",
)

# ── 글자 크기 (#296, 12/23 조영동): 13~20. 옵션과 Ctrl + · Ctrl − · Ctrl 0 · Ctrl + 휠.
# 기본은 14 → 16 (12/23 조영동: 질문 · 봇 답 · 근거는 글이 길어서 조금 크게)
# 크게 해도 옆으로 안 넘치게 숫자 칸 · 제목 줄은 접히고, 결과 목록의 쪽 번호는 가운데에 둔다
rep('["14",{en:"14 · default",ko:"14 · 기본"}]', '["14",{en:"14",ko:"14"}]')
rep('theme:"dark",font:"14"', 'theme:"dark",font:"16"')
rep(
    '["15",{en:"15 · large",ko:"15 · 크게"}]]),null]',
    '["15",{en:"15",ko:"15"}],["16",{en:"16 · default",ko:"16 · 기본"}],["18",{en:"18 · large",ko:"18 · 크게"}],["20",{en:"20 · largest",ko:"20 · 아주 크게"}]]),{en:"Also Ctrl with + or -, or Ctrl and the wheel.",ko:"Ctrl과 마우스 휠, Ctrl과 +, -로도 바꿔요."}]',
)
rep(
    ".wrap,.menu{zoom:var(--fz,1)}\n",
    """.wrap,.menu{zoom:var(--fz,1)}
.big .nums.six{grid-template-columns:repeat(3,minmax(0,1fr))}.big .nums.six>:nth-child(4){border-left:0;padding-left:0}@media(max-width:1000px){.nums.six{grid-template-columns:repeat(3,minmax(0,1fr))}.nums.six>:nth-child(4){border-left:0;padding-left:0}}.ph1{flex-wrap:wrap}#v-checks{overflow-x:auto}
.pager{display:grid;grid-template-columns:1fr auto 1fr}.pager>:nth-child(3){justify-self:end}
""",
)
rep(
    'r.style.setProperty("--fz",v.font/14);',
    'r.style.setProperty("--fz",v.font/14);r.classList.toggle("big",v.font>=18);r.style.setProperty("--ff",FF[v.face]||FF.pretendard);',
)
rep(
    " const applyLook=v=>",
    ' const FS=["13","14","15","16","18","20"];\n const applyLook=v=>',
)
rep(
    ' $("optOpen").addEventListener("click",()=>open(false));',
    """ /* 글자 크기: 누르면 바로 바뀌고 저장된다. 0은 기본(16) */
 const fzStep=d=>{const f=d?FS[FS.indexOf(saved.font)+d]:DEF.font;if(!f||f===saved.font)return;saved.font=f;applyLook(saved);const api=window.pywebview&&window.pywebview.api;if(api)api.save_look(saved)};
 addEventListener("keydown",e=>{if(!(e.ctrlKey||e.metaKey)||e.altKey)return;const d={Equal:1,NumpadAdd:1,Minus:-1,NumpadSubtract:-1,Digit0:0,Numpad0:0}[e.code];if(d===undefined)return;e.preventDefault();if(opt.hidden)fzStep(d)});
 /* Ctrl + 휠: 창 전체 확대 대신 글자 크기를 한 칸씩. 터치패드는 조금씩 와서 모았다가 바꾼다 */
 let fzW=0;addEventListener("wheel",e=>{if(!(e.ctrlKey||e.metaKey))return;e.preventDefault();e.stopPropagation();if(!opt.hidden)return;if(fzW*e.deltaY<0)fzW=0;fzW+=e.deltaY;if(Math.abs(fzW)>=50){fzStep(fzW<0?1:-1);fzW=0}},{passive:false,capture:true});
 $("optOpen").addEventListener("click",()=>open(false));""",
)
rep(
    '[{en:"Options",ko:"옵션 열기"},"Ctrl+,"],',
    '[{en:"Options",ko:"옵션 열기"},"Ctrl+,"],[{en:"Text larger or smaller (0 resets)",ko:"글자 크게 · 작게 (0은 기본)"},"Ctrl + - 0 · 휠"],',
)

# ── 봇 설명서 (12/18 조영동): 새 검사의 봇 칸. 봇 설정 파일의 profile에 저장한다 (봇에게는 안 보낸다)
rep(
    '<input class="mono" id="sHead" readonly></label>',
    """<input class="mono" id="sHead" readonly></label>
          <div class="pf wide" id="pf"><div class="pfh"><b>봇 설명서</b><small>선택 · 봇에게는 안 보내고 봇 설정 파일에 적어 둬요</small><span id="pfMsg" role="status"></span><button type="button" class="tbtn" id="pfSave" disabled>저장</button></div>
           <label>주제<input data-pf="topic" maxlength="1000" placeholder="예: 실손의료보험 약관 상담"></label>
           <label>대상<input data-pf="audience" maxlength="1000" placeholder="예: 보험 용어를 잘 모르는 가입 고객"></label>
           <details><summary>더 보기 <small>해야 할 것 · 하면 안 되는 것</small></summary><div>
            <label>해야 할 것<textarea rows="3" data-pf="must" maxlength="1000" placeholder="예: 답할 때 약관 몇 쪽인지 같이 알려 주기"></textarea></label>
            <label>하면 안 되는 것<textarea rows="3" data-pf="must_not" maxlength="1000" placeholder="예: 약관에 없는 보장을 된다고 말하지 않기"></textarea></label></div></details></div>""",
)
rep(
    "/* 검사 시작 (#237):",
    """/* 봇 설명서: 저장 안 한 글은 봇마다 PFD에 들고 있어서 봇을 바꿨다 와도 남는다 */
const PFD={},PFE=()=>[...document.querySelectorAll("#pf [data-pf]")],pfBot=()=>DATA.setup.bots[+$("sBot").value];
const pfDirty=b=>!!b&&!!PFD[b.full]&&PFE().some(e=>(PFD[b.full][e.dataset.pf]||"").trim()!==(b.profile[e.dataset.pf]||""));
function pfBtn(){const b=pfBot();$("pfSave").disabled=!(window.pywebview&&window.pywebview.api)||!pfDirty(b)}
function pfFill(){const b=pfBot(),v=b?PFD[b.full]||b.profile:{},m=$("pfMsg");PFE().forEach(e=>{e.value=v[e.dataset.pf]||"";e.readOnly=!b||b.example});
 $("pf").querySelector("details").open=!!(v.must||v.must_not);m.className="";m.textContent=b&&b.example?"예시 봇은 고칠 수 없어요":"";pfBtn()}
async function pfSave(){const b=pfBot(),m=$("pfMsg");if(!pfDirty(b))return true;const sent=PFD[b.full],r=await window.pywebview.api.save_profile(b.full,sent);
 if(r.ok){b.profile=r.profile;if(PFD[b.full]===sent)delete PFD[b.full]}
 if(pfBot()===b){m.className=r.ok?"":"bad";m.textContent=r.ok?"저장했어요":r.error;pfBtn()}return r.ok}
PFE().forEach(e=>{e.addEventListener("input",()=>{const b=pfBot();if(!b)return;PFD[b.full]=Object.fromEntries(PFE().map(x=>[x.dataset.pf,x.value]));$("pfMsg").textContent="";pfBtn()});
 if(e.tagName==="INPUT")e.addEventListener("keydown",k=>{if(k.key==="Enter"){k.preventDefault();if(!k.isComposing)pfSave()}})});
$("pfSave").addEventListener("click",pfSave);$("sBot").addEventListener("change",pfFill);
/* 검사 시작 (#237):""",
)
rep(
    "(준비 중)</option>'}\n setupFill()}",
    "(준비 중)</option>';pfFill()}\n pfBtn();setupFill()}",
)
rep(
    'M=$("sMsg");if(!api||RUNNING)return;',
    'M=$("sMsg");if(!api||RUNNING)return;\n if(!await pfSave()){M.className="smsg bad";M.textContent="봇 설명서를 저장하지 못해서 시작하지 않았어요";return}',
)
rep(
    '$("askGo").disabled=!api()||busy;',
    'const bp=S&&S.bots[+sel.value],pr=bp?bp.profile:{};$("askPf").textContent=[pr.topic&&"봇 주제 · "+pr.topic,pr.audience&&"대상 · "+pr.audience].filter(Boolean).join("   ");\n  $("askGo").disabled=!api()||busy;',
)
rep(
    '<div class="sugg" id="sugg"></div>',
    '<p class="askpf" id="askPf"></p><div class="sugg" id="sugg"></div>',
)
rep(
    ' $("sugg").addEventListener("click",e=>{',
    ' $("askBot").addEventListener("change",()=>window.askView());\n $("sugg").addEventListener("click",e=>{',
)
rep(
    "</style>",
    """.pf{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 18px;border-top:1px solid var(--hair);padding-top:14px}.pfh,.pf details{grid-column:1/-1}.pfh{display:flex;align-items:center;gap:10px;font-size:13px}.pfh small,.pf summary small{color:var(--dim);font-size:11.5px;font-weight:400}.pfh span{margin-left:auto;font-size:12px;color:var(--mute)}.pfh span.bad{color:var(--red)}.pfh .tbtn[disabled]{opacity:.45;cursor:not-allowed}
.pf summary{cursor:pointer;font-size:12.5px;color:var(--mute);width:max-content}.pf details>div{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 18px;padding-top:10px}.pf textarea{resize:vertical;width:100%;box-sizing:border-box;background:var(--bg2);border:1px solid var(--hair);padding:9px 14px;color:var(--ink);font:13.5px/1.5 inherit;font-family:inherit}.pf textarea:focus-visible{outline:1px solid rgba(198,244,50,.5);outline-offset:0}.pf textarea[readonly]{color:var(--mute)}.askpf{margin:10px 0 0;font-size:12.5px;color:var(--mute);white-space:pre-wrap;overflow-wrap:anywhere}.askpf:empty{display:none}
</style>""",
)

# ── 결과가 하나도 없을 때 (처음 깐 사람): 빈 화면으로 열고 새 검사로 갈 수 있게
rep(
    "if(DATA&&DATA.runs.length){loadRun(0);runsTable();",
    "if(DATA){if(DATA.runs.length)loadRun(0);runsTable();",
)
rep("[DATA.runs[0].file,", "[DATA.runs[0]&&DATA.runs[0].file,")
rep(
    'if(!location.hash)location.hash="results";',
    'if(!location.hash)location.hash=DATA.runs.length?"results":"checks";',
)
rep(
    '(key==="results"?" · "+DATA.runs[RUN].name:"")',
    '(key==="results"&&DATA.runs.length?" · "+DATA.runs[RUN].name:"")',
)
rep(
    "function results(){const r=DATA.runs[RUN],",
    """function results(){$("v-results").classList.toggle("none",!DATA.runs.length);
 if(!DATA.runs.length){$("rDone").innerHTML='아직 검사 결과가 없어요. <a href="#setup">새 검사</a>에서 시작하면 여기에 나와요.';return}
 const r=DATA.runs[RUN],""",
)
rep(
    '$("runs").innerHTML=rs.map(',
    """if(!rs.length){$("runs").innerHTML='<tr><td colspan="9">아직 검사가 없어요. <a href="#setup">새 검사</a>에서 시작해요. 봇이 없으면 터미널에서 <span class="mono">marker demo</span>로 연습봇을 켜 볼 수 있어요.</td></tr>';return}
 $("runs").innerHTML=rs.map(""",
)
# 키가 없으면 키 없이 도는 m0을 먼저 골라 둔다 (m2로 시작하면 바로 멈춰서)
rep(
    '$("sJudge").innerHTML=S.judges.map(j=>`<option value="${esc(j.name)}"${j.name===S.defaultJudge?" selected":""}>',
    'const j0=DATA.keys.OPENAI_API_KEY?S.defaultJudge:"m0";$("sJudge").innerHTML=S.judges.map(j=>`<option value="${esc(j.name)}"${j.name===j0?" selected":""}>',
)
rep(
    "</style>",
    "#v-results.none>:not(.ph1),#v-results.none .acts{display:none}\n</style>",
)

# ── 폭 (12/18 조영동): 창을 키우면 본문이 가운데로 몰려 양옆이 비던 것. 왼쪽 여백은 고정하고 창 끝까지 쓴다.
# 제목 · 구분선 · 섹션은 같은 폭. 새 검사는 넓으면 2단(봇 | 질문 · 채점)이라 입력칸이 너무 길어지지 않는다
rep(
    "</style>",
    """.app .wrap{max-width:none;margin:0;padding-left:32px;padding-right:32px}.form{max-width:none}
.app #v-todo{padding-left:32px}.app .todo{margin-left:0;margin-right:0}
.fi p{max-width:110ch}.ph1 p{max-width:90ch}
@media(min-width:1440px){.form{grid-template-columns:repeat(2,minmax(0,1fr));column-gap:48px;align-items:start;grid-template-rows:auto 1fr}.form fieldset:nth-of-type(1){grid-row:1/3}.form>.submit,.form>.smsg,.form>.slog{grid-column:1/-1}}
.qbox{position:relative;display:grid}.form .qbox input{padding-right:46px;width:100%;box-sizing:border-box}
.qg{position:absolute;left:15px;right:46px;top:0;height:36px;display:flex;align-items:center;overflow:hidden;white-space:pre;pointer-events:none;font-size:12.5px;color:var(--dim)}.qg i{font-style:normal;visibility:hidden}
.qg kbd{font:11px "JetBrains Mono",monospace;margin-left:10px;padding:1px 6px;border:1px solid var(--hair2);border-radius:4px;color:var(--mute)}
.qdir{all:unset;box-sizing:border-box;position:absolute;right:1px;top:1px;width:38px;height:34px;display:grid;place-items:center;border-left:1px solid var(--hair);border-radius:0 6px 6px 0;color:var(--mute);cursor:pointer}.qdir:hover{color:var(--ink);background:var(--bg3)}.qdir:focus-visible{outline:2px solid var(--lime)}
.form .fld label{display:block}.form .fld small.bad{color:var(--red)}.fld small.bad:empty{display:none}
</style>""",
)

# ── 판정 이름 + 코드 이름 (12/22): "오답 지어냄" 아래에 hallucination
rep(
    "</style>",
    """.ri .tag,.fi .tag{white-space:normal;flex-wrap:wrap;gap:1px 6px}.ri .tag code,.fi .tag code{flex-basis:100%;padding-left:13px;line-height:1.3}
.setup dd small{font-family:"Pretendard Variable",system-ui,sans-serif}.rt .hm-off{margin-left:6px;padding:0 5px;border:1px solid var(--red);border-radius:3px;color:var(--red);font:10.5px "Pretendard Variable",system-ui,sans-serif}.rx p code{font:11.5px "JetBrains Mono",monospace;color:var(--dim)}
</style>""",
)

# ── 되묻기 (#291): 새 검사의 "되묻기 켜기"(marker run --clarify) + 결과 · 실시간의 대화 보기
rep(
    '<label>질문 개수<select id="sLim"></select></label>\n',
    """<label>질문 개수<select id="sLim"></select></label>
          <label class="ck wide"><input type="checkbox" id="sClar"><span><b>되묻기 켜기</b><small id="sClarH"></small></span></label>
""",
)
rep(
    "</style>",
    """.form .ck{display:flex;gap:10px;align-items:flex-start;cursor:pointer;justify-self:start}.form .ck input:not([type=radio]){width:16px;height:16px;padding:0;margin:3px 0 0;flex:none;accent-color:var(--lime);cursor:pointer}
.ck b{display:block;font-weight:400;font-size:13.5px;color:var(--ink);line-height:22px}.form .ck small{display:block;margin-top:2px;line-height:1.6}
.cq{display:inline-block;margin-left:6px;padding:0 6px;border:1px solid var(--hair2);color:var(--mute);border-radius:4px;font-size:11px;line-height:16px}
.rx .turns{margin-left:56px}.turn p,.rx .turn p{margin:0;padding:0;white-space:pre-wrap;overflow-wrap:anywhere;color:var(--ink)}.turn:first-child{border-top:0}
.fi .turns{margin-top:8px;cursor:default}.fi .turn p{font-size:13.5px}.fi .tk{margin-top:5px;font-size:12px;color:var(--mute)}.fi:not(.open) .turns,.fi.open .tk{display:none}
</style>""",
)
rep(
    'b=S.bots[+$("sBot").value],j=$("sJudge").value,llm=S.llmJudges.includes(j);',
    'b=S.bots[+$("sBot").value],j=$("sJudge").value,llm=S.llmJudges.includes(j),clar=$("sClar").checked;',
)
rep('$("sKey").innerHTML=!llm?\'', '$("sKey").innerHTML=!llm&&!clar?\'')
rep(
    '(n?" --limit "+n:"");\n',
    """(n?" --limit "+n:"")+(clar?" --clarify":"");
 const qs=(DATA.questionSets||[]).find(x=>x.path===q);
 $("sClarH").textContent="봇이 조건을 되물으면, 질문 파일에 적힌 조건을 주고 이어서 물어요. 규칙 채점이어도 OpenAI 키가 필요해요."+(!qs?"":qs.conditions?" 이 파일에는 조건이 적힌 질문이 "+qs.conditions+"개 있어요.":' 이 파일에는 적힌 조건이 없어서, 봇이 되물으면 "질문에 조건이 다 있어요"라고만 답해요.');
""",
)
rep(
    '(llm?"LLM 채점이라 OpenAI 키로 비용이 들어요 · ":',
    '(llm?"LLM 채점"+(clar?"과 되묻기 판단":"")+"에 OpenAI 키로 비용이 들어요 · ":clar?"규칙 채점이지만 되묻기 판단에 OpenAI 키로 비용이 들어요 · ":',
)
rep(
    'judge:$("sJudge").value,limit:$("sLim").value});',
    'judge:$("sJudge").value,limit:$("sLim").value,clarify:$("sClar").checked});',
)
rep('["sBot","sJudge","sQ","sLim"]', '["sBot","sJudge","sQ","sLim","sClar"]')
# 대화 보기: 되물음이 있었던 문항만 (dialogue가 null이면 예전과 똑같이 보인다)
rep(
    "/* one verdict list + detail",
    """const talkN=x=>"되묻기"+(x.clarifyCount?" "+x.clarifyCount+"번":"");
const talkHTML=x=>`<div class="turns">${x.dialogue.map(t=>`<div class="turn ${t.role==="marker"?"m":""}"><span>${t.role==="marker"?"MARKER":"봇"}</span><p>${esc(t.error?"(봇 오류) "+t.error:t.text||"(빈 답)")}</p></div>`).join("")}</div>`;
/* one verdict list + detail""",
)
rep(
    '.join(" · "))}${warnTag(i)}</p>',
    '.join(" · "))}${it.dialogue?`<span class="cq">${talkN(it)}</span>`:""}${warnTag(i)}</p>',
)
rep(
    '${open?`<div class="rx">',
    '${open?`<div class="rx">${it.dialogue?`<p><span class="fl">대화</span></p>${talkHTML(it)}`:""}',
)
rep(
    '${open?"접기 ▴":"더 보기 ▾"}',
    '${open?"접기 ▴":it.dialogue?"대화 보기 ▾":"더 보기 ▾"}',
)
rep(
    'el.querySelector(".more").hidden=!',
    'el.querySelector(".more").hidden=!(IT[+el.dataset.i]||{}).dialogue&&!',
)
rep(
    '${li("이유","y",x.reason)}</div>',
    '${li("이유","y",x.reason)}${x.dialogue?`<p class="tk">${talkN(x)} · 대화 보기 ▾</p>${talkHTML(x)}`:""}</div>',
)

# ── 형광펜 (#298): 결과 · 실시간의 봇 답과 정답에 report.html과 같은 곳을 같은 뜻으로 칠한다 (조각은 dashboard.item이 정함)
rep(
    "</style>",
    """mark.mk{border-radius:3px;padding:1px 3px;font-weight:500;color:var(--ink)}mark.mk.miss,:root[data-theme=light] mark.mk.miss,mark.mk.wrong,:root[data-theme=light] mark.mk.wrong{background:rgba(242,107,107,.38);color:var(--ink)}mark.mk.extra,:root[data-theme=light] mark.mk.extra{background:rgba(232,191,106,.42);color:var(--ink)}mark.mk.hit,:root[data-theme=light] mark.mk.hit,mark.mk.right,:root[data-theme=light] mark.mk.right{background:rgba(70,180,120,.34);color:var(--ink)}
.mkkey{display:flex;flex-wrap:wrap;gap:4px 18px;margin:0 0 12px;font-size:12.5px;color:var(--mute)}.mkkey[hidden]{display:none}
.rb .rq .q,.fi>div>p:first-child{font-size:18px;font-weight:600;line-height:1.45;color:var(--ink)}.ri .id,.fi .id{line-height:26px}.rb .rs{margin:3px 0 8px}
.app .title .wc i:hover{background:rgba(255,255,255,.14);color:#fff}:root[data-theme=light].app .title .wc i{color:#5d5d58}:root[data-theme=light].app .title .wc i:hover{background:rgba(0,0,0,.1);color:#141414}.app .title .wc i.x:hover,:root[data-theme=light].app .title .wc i.x:hover{background:#c42b1c;color:#fff}
</style>""",
)
rep(
    "/* one verdict list + detail",
    """const mkText=(parts,t)=>parts?parts.map(([s,c])=>c?`<mark class="mk ${c}">${esc(s)}</mark>`:esc(s)).join(""):esc(t);
/* one verdict list + detail""",
)
rep(
    'const cell=(l,c,t)=>t?`<p class="cl ${c}"><span class="fl">${l}</span>${esc(t)}</p>`:"";',
    'const cell=(l,c,t,parts)=>t?`<p class="cl ${c}"><span class="fl">${l}</span>${mkText(parts,t)}</p>`:"";',
)
rep('${cell("봇 답","a",d[6])}', '${cell("봇 답","a",d[6],it.answerMarks)}')
rep('"정답 칸이 비어 있어요.")):""}', '"정답 칸이 비어 있어요."),it.goldMarks):""}')
rep(
    '<div class="chips" id="chipsR"></div></div>\n',
    '<div class="chips" id="chipsR"></div></div>\n          <p class="mkkey" id="mkR" hidden></p>\n',
)
rep(
    ' $("rT").textContent="결과 · "+r.name;\n',
    """ $("rT").textContent="결과 · "+r.name;
 $("mkR").hidden=!r.legend.colors.length;$("mkR").innerHTML=r.legend.colors.map(([c,n,t])=>`<span><mark class="mk ${c}">${esc(n)}</mark> ${esc(t)}</span>`).join("")+(r.legend.note?`<span>${esc(r.legend.note)}</span>`:"");
""",
)
rep(
    'li=(l,c,t)=>t?`<p class="${c}"><span class="fl">${l}</span>${esc(t)}</p>`:"";',
    'li=(l,c,t,parts)=>t?`<p class="${c}"><span class="fl">${l}</span>${mkText(parts,t)}</p>`:"";',
)
rep('x.answer||"(빈 답)")}', 'x.answer||"(빈 답)",x.error?null:x.answerMarks)}')
rep(
    'li("정답","g",x.gold||(x.type==="trap"?"문서에 없음. 없다고 답해야 함.":""))',
    'li("정답","g",x.gold||(x.type==="trap"?"문서에 없음. 없다고 답해야 함.":""),x.goldMarks)',
)

# ── 글꼴 고르기 (#298, 12/23 조영동): 옵션 > 화면. 글자 크기도 여기서만 고른다 (왼쪽 아래 버튼은 뺌)
t = t.replace('"Pretendard Variable"', "var(--ff)")
rep(
    "html,body{margin:0;height:100%}",
    ':root{--ff:"Pretendard Variable"}\nhtml,body{margin:0;height:100%}',
)
rep(
    "&family=JetBrains+Mono:wght@400;500&display=swap",
    "&family=JetBrains+Mono:wght@400;500&family=Noto+Sans+KR:wght@400..700&family=Nanum+Gothic:wght@400;700&display=swap",
)
rep(
    '   [{en:"Font size",ko:"글꼴 크기"}',
    '   [{en:"Font",ko:"글꼴"},sel("face",[["pretendard",{en:"Pretendard · default",ko:"Pretendard · 기본"}],["noto",{en:"Noto Sans KR",ko:"본고딕 (Noto Sans KR)"}],["nanum",{en:"Nanum Gothic",ko:"나눔고딕"}],["system",{en:"System font",ko:"컴퓨터 기본 글꼴 (맑은 고딕 등)"}]]),null],\n   [{en:"Font size",ko:"글자 크기"}',
)
rep('theme:"dark",font:"16"', 'theme:"dark",face:"pretendard",font:"16"')
rep(
    ' const FS=["13"',
    """ const FF={pretendard:'"Pretendard Variable"',noto:'"Noto Sans KR"',nanum:'"Nanum Gothic"',system:'"Malgun Gothic","Apple SD Gothic Neo"'};\n const FS=["13\"""",
)
rep('if(k==="theme"||', 'if(k==="theme"||k==="face"||')

# ── 비교 화면의 고르는 칸 (#298): 이름을 칸 위에, 화살표는 두 칸 가운데. 고를 결과가 없으면 안내를 넣는다
rep(
    '<div class="pick"><span>이전</span><select id="cA"></select><span>→ 이후</span><select id="cB"></select></div>',
    '<div class="pick"><label><span>이전</span><select id="cA"></select></label><i aria-hidden="true">→</i><label><span>이후</span><select id="cB"></select></label></div>',
)
rep(
    ".mkkey[hidden]{display:none}\n",
    """.mkkey[hidden]{display:none}
.pick{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:16px;align-items:end;max-width:860px}.pick label{display:grid;gap:6px;min-width:0}.pick select{width:100%;height:38px;border-radius:6px;text-overflow:ellipsis}.pick select:disabled{color:var(--dim);opacity:1}.pick>i{font-style:normal;font-size:16px;line-height:38px;color:var(--mute)}
""",
)
rep(
    " if(runs.length<2){",
    """ A.disabled=B.disabled=runs.length<2;
 if(runs.length<2){const o=t=>`<option>${esc(t)}</option>`;A.innerHTML=o(runs[0]?runs[0].name+" · "+runs[0].markerVersion:"아직 결과가 없어요");B.innerHTML=o("비교할 결과가 없어요");A.dataset.n="";""",
)
rep(
    "if(A.options.length!==runs.length){",
    "if(A.dataset.n!==String(runs.length)){A.dataset.n=runs.length;",
)

# ── 채점기 이름 (12/23 조영동): m번호 대신 쉬운 이름, 번호는 작은 글씨로. 명령(--judge m2)은 그대로.
# m1은 새 검사에서 고를 때만 숨긴다. 전에 m1로 채점한 결과는 그대로 열리고 이름도 보인다
rep(
    'const judgeName=v=>((DATA.setup&&DATA.setup.judges||[]).find(j=>j.name===v)||{}).label||"";',
    """const judgeOf=v=>(DATA.setup&&DATA.setup.judges||[]).find(j=>j.name===v)||{},judgeName=v=>judgeOf(v).label||v,judgeText=v=>judgeOf(v).label?judgeName(v)+" ("+v+")":v,judgeTag=v=>esc(judgeName(v))+(judgeOf(v).label?` <small class="jno">${esc(v)}</small>`:"");""",
)
rep(
    "<dd>${esc(r.markerVersion)} <small>${esc(judgeName(r.markerVersion))}</small></dd>",
    "<dd>${judgeTag(r.markerVersion)}</dd>",
)
rep(
    '<td class="mono">${esc(r.markerVersion)}</td>',
    "<td>${judgeTag(r.markerVersion)}</td>",
)
rep(",v=esc(r.markerVersion);", ",v=esc(judgeName(r.markerVersion));")
rep(
    'runs[0].name+" · "+runs[0].markerVersion:',
    'runs[0].name+" · "+judgeText(runs[0].markerVersion):',
)
rep(
    "${esc(r.name)} · ${esc(r.markerVersion)}</option>",
    "${esc(r.name)} · ${esc(judgeText(r.markerVersion))}</option>",
)
rep(
    "${esc(R[k].name)} · ${esc(R[k].markerVersion)}</option>",
    "${esc(R[k].name)} · ${esc(judgeText(R[k].markerVersion))}</option>",
)
rep(
    '<b>${esc(a.markerVersion)} ${sameJ?"=":"→"} ${esc(b.markerVersion)}</b>',
    '<b>${judgeTag(a.markerVersion)} ${sameJ?"=":"→"} ${judgeTag(b.markerVersion)}</b>',
)
rep(
    '" · "+r.markerVersion+" ("+r.modified+")"',
    '" · "+judgeText(r.markerVersion)+" · "+r.modified',
)
rep(
    'val(SU.defaultJudge+" · "+((SU.judges||[]).find(j=>j.name===SU.defaultJudge)||{}).label)',
    "val(judgeText(SU.defaultJudge))",
)
rep(
    "m1 · m2로 채점하면 채점할 글이 OpenAI로도 가요.",
    "AI로 채점하면 채점할 글이 OpenAI로도 가요.",
)
rep("With m1 or m2, the text", "With AI judging, the text")
rep("바로 채점해요 (m0 · 키 없이).", "바로 채점해요 (규칙 채점 · 키 없이).")
rep("m0 · Ctrl+Enter로 보내기", "규칙 채점 · Ctrl+Enter로 보내기")
rep('" · m0 · "+r.setPath', '" · 규칙 채점 · "+r.setPath')
rep(
    'S.judges.map(j=>`<option value="${esc(j.name)}"${j.name===j0?" selected":""}>${esc(j.name)} · ${esc(j.label)}${j.name===S.defaultJudge?" (기본)":""}</option>`)',
    'S.judges.filter(j=>!j.hidden).map(j=>`<option value="${esc(j.name)}"${j.name===j0?" selected":""}>${esc(j.label)}${j.name===S.defaultJudge?" (기본)":""}</option>`)',
)
rep(
    "<option disabled>m3 · 문서 근거로 채점 (준비 중)</option>",
    "<option disabled>문서 근거로 채점 (준비 중)</option>",
)
rep(
    '<label>채점기<select id="sJudge"></select></label>',
    '<label>채점기<select id="sJudge"></select><small class="jnote" id="sJudgeH"></small></label>',
)
rep(
    ' $("sClarH").textContent=',
    ' $("sJudgeH").innerHTML=esc(judgeOf(j).note||"")+` <span class="jno">${esc(j)}</span>`;\n $("sClarH").textContent=',
)
rep(
    ".mkkey[hidden]{display:none}\n",
    '.mkkey[hidden]{display:none}\n.jno{font:11px "JetBrains Mono",monospace;color:var(--dim)}.form label,.form .fld{align-content:start}.jnote{display:block;margin-top:5px;font-size:12px;line-height:1.5;color:var(--mute)}\n',
)

# ── 고정폭 글꼴에 없는 한글이 깨져 보이지 않게 본문 글꼴로 잇는다. 이름과 버전이 같은 봇은 한 번만 적는다 (#298)
t = t.replace(
    '"JetBrains Mono",ui-monospace,monospace', '"JetBrains Mono",var(--ff),monospace'
)
t = t.replace('"JetBrains Mono",monospace', '"JetBrains Mono",var(--ff),monospace')
rep(
    "const judgeOf=v=>",
    'const botText=r=>r.botVersions.map(v=>v.replace(/^(\\S+) \\1$/,"$1")).join(", ");\nconst judgeOf=v=>',
)
rep(
    '<b>${esc(a.botVersions.join(", "))} ${sameBot?"=":"→"} ${esc(b.botVersions.join(", "))}</b>',
    '<b>${esc(botText(a))} ${sameBot?"=":"→"} ${esc(botText(b))}</b>',
)
# 창 제목줄 그림도 작업 표시줄(marker.ico)과 같은 형광펜으로 (#306)
MARK = (
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAO00lEQVR42t2be5BU1Z3HP+fcc+/t7mEGGJDn"
    "oDxWAyqDDyQiuJQuhtJsyphS0DDAkkoKTdawJCHWqrsFFdgYd8EV3PVZtWtWQN1KlY8lBHeLsEYFQWXVuKMb"
    "RYZBGF4iw8z0697z2z/6dk8PdA8zw0wCOVWn+va5t0/f7+/9+51zFKWbA4TR9QXGmK8DXwEmAkMAn7OzpYFD"
    "wPvAK0EQvAA0lMBUaKoceN/3xwRB8GOl1GygmnOzfS4izxtjHkyn05+WIoI66VoB1hizCHgQqIru2ZOeOZub"
    "RB1AR5/NwI+DIHg8Gis84xQB04B1HOdhpdRPIjEPiu6dC+CLmaQikCEQB/5cKVUtIpuKcBcuDBA6jrNGKfV9"
    "IBuBds4R0J0RI8/xQCl1jVJqkIj8MsJsnbxeuK77HWBFBN49x4GXIoQDZJVSUx3H2W+tfQtw8qIyyhjzv5Go"
    "qD8y8KXsQzIIgouBRg2I4zj3ARWRsftjBZ+XBAtURJhFATUR9/t14hrP2qY1aJ17ZREhDLskBQAtQRBcbIwx"
    "twKVkbV0zjXwmYwUuXaF52tseFopCIFKY8ytjtZ6GTAuoow+Z8A7ikzGcsE4n+/9cBA33lxJEDrs/r8Uxqiu"
    "SIEClDLG7ANGFg2e9c1xFOm05cIJHi/9ejSjh/oEQIDl/nv2808PHsV1DUoJ1nZKgM+UMSYNeOeS2IehUFnl"
    "8B9vjOGS8XGOtVm0yt0b6Gsef/IYS+9sBFEYoxApO11Gn0vgVSSfIvDP60ZQOz7OsVSI54ExoJTiaEq46zsD"
    "+fmL51M1wCDS/rsSzcvbgDOLO5VCa41S6ow7qLIv7BhFJh2y/KFhfKuumsNJi+uqdruuwHGgOQVTL0ngVYds"
    "fvEEruuUlQLTc1HUaK0JgoAgm+1lHXcwJvdqYeTXjFGkUgHz7hzEksXncTiVA18AptpNmDHC0TBgxp9VEo8f"
    "JZO2aIeSRDA9AQ6QyWQAcI1h5IgR9B8wIOLgye5WFWyOiEShSO7TWotIzn/nZTuTyXDw0CGSyWTh/1zPIZUK"
    "uea6SlatHcnxjKCdYt2WDibcWiHmaY4csWQy4UnPngEBHMchnU4DcNVVVzF37lyuu+46zj//fCoqKroej0Zv"
    "IyLt4PNWKZOhqamJHTt2sG7dOl577Te0tqaoucDjyQ01iBJCAa1K23YrCq00gbWsWnaIMBSMUWUDJGWMke6A"
    "Hz16NCtXruT2228vSENftba2VsaP/xKHDjfx4n+P4eopCb5I5fS8jFsnCITBccOy5QdYtewAvu8ShuUhmu6A"
    "nzlzJs888wxDhw4t3AvDkN27d3PkyBFsKaerOqhn7iKvCsVhhwgCxONxRo0aRf/+/bnjm7fT2PgZa35+AdOn"
    "9ONwMsR1dbsERbmNiuYJAsvAuMPG/zzG6uUH8TwXazvnr+kq+Ouvv56NGzfieTmveaKlhccefZT169fz0Ucf"
    "FXT2zF2dYvjw4dTUDGfHjre5c+lwvjVvIEdSNgJfZFek3Tfm9X7vgRRLFn4W2SPpLAY4vQporQnDkBHDh/PO"
    "rl1UV1ejtWbnWztZMH8B9fX1BSIV1EEV2b/uAI/KFtYK1gZYC9fd2J/nN44hlbE5oOpkAyuFuEAEEj7cdmMD"
    "W3/Vgu87nYp+lyRAKUUYhjzws58xePBgRIRdu97hhpk3cPz4ceLxOGEYdjRmUiZYOM27iM094ziKMHQYNz7G"
    "E8+Mwto8o8tPEIYwOO6wfHkTW391gljMEARd40JZCdBak8lkmDhxIu+88w6O45BMJpk8eTL19fXE43Gykf93"
    "iqxSWGRuc7FCpJ/5caEQNOVE1xaIpxTYUIglFC/9ZgxXXJbgeMriOKqEa819DwJhQNywafMX1N24FxOpiXRR"
    "Cs3p/P2cOXMKQclTTz1FfX09sVisAB4ouEYA13UREZRShVghF5w4OdCKDuNKqQ4E1A78/ROj+PJlFRxOhkWZ"
    "3amGz1qI+4qGfSmWLNxfsAfSDRUs68fyFv3aa68tfF+/fj1KqSKOKYIgYP78+Tz//PPU1c0lm81iHEM2m+Wa"
    "qdfw7LPPcv999+VCXBRhEDJ+/HjWrVvH6tWrqaysBATHUWSzlkmTK/j2HQM5mrLoUzjf0fOpKAD8ywX7OHgg"
    "wHV1ueyvExEwRk7uruuK1loSiYTs3r1bRESampqkurpalFLiuq54nieAXH755VLcJk2qFa2UDBgwQPbt21cY"
    "r6urE0CMMbLtjW2F8RUrfiKAxGIxcT1XHEfLfX83XL6Qy+WAnSR7krXSmK2VxkytNGYmyt70pdKYuVQ+bbtU"
    "WmSS3P3XQwSU+DFXSmE5XdedRWue5xXc3rFjx2hpaSmy9jnu5O+3u02DFcEYQywWa0+7oueUUvgxv0hlvCJD"
    "KIwe57Hy3ibmfuNTWj4P6R9zyGlbPlFSZAOojht+8fJx1v70CL5vsKH0zO+WkwCllPTv37/Axfr6evE8TxzH"
    "Edd1C8+BksWLF8vWrVvl7rvvFkB83xdAbrrpJtmyZYusfmh1jsPRvJMnXymbN2+Wp59+WgYPHizGOGJMbs5t"
    "H4+X1U+OEEAuGBOXV978Ezkhl8meZK3sTU+ShlStHAxr5c1PLpJBg11xHEc8z/SI+8YYOS0BGhsbyxKgMEl7"
    "ubnDHMXjWuuS44B4nhFw5MLxCdnTdom0yCR5+bVxMmxk7tlVj9fIcblC9mUnyZ62iXIgO1GmTK/Mib7v9hh8"
    "pyrQ7sJPXyXzfR/P8/B9v4MKFY/nLX2xavm+j+u6KA1KWa6YmmBg3KWpxTJtWj9+vetCZn61kh8u2seihXsJ"
    "0gEj4y5/u/QAO17L+fuwp6Lf1VBYuhDWhWVSrXLjp+YMuXT1y9NiKHJlrOYUVJ/nseHlcaxauZ8Hlx3idx+m"
    "uWJKJU+uOUK/fhWk05kzDr3NmZSntKPOuIoqImQzQv+BHjNmVdAmIVrnQuPWNqEqobj3/iG8/z9ZNv7iC97e"
    "foLJk69k7tw6lvzgB3iuWzoJ6y0CqDL1qTCEbDbojTInYPnabVVcVBPnaDpE61yscV5Cs+2tFu75XhO7diSp"
    "rq7illtuYcWKn/LGtjdABK113xKgFOetFSr6Kb5xxyDOGxbl26pjaq4AkfyFjYZVgajWQsJTbNvWxvZXW/ju"
    "jwbRFghiFY6jMFp44IGD/MPyQ6RTGqVCJoy/hKee+hcAmpubOxRX+s4GnPIHCq2FxzaMYvZNA2jrdDVFnbRf"
    "oT2OD4H+GG5b8Dt8XzFsWAxjwNeaMG35i282sOmFZoxxSCQ0bW2AziVnWmuMYzqV0D6RAK0VmUzIhIn9mHlT"
    "FQ2tAUpUTiyiIkdxYlPIx6OXVO2FG8RqmnWaRXcP5b23Gpk85kP+7aUxXFzrMfdre3hjayuxuCEM2tf7lNDB"
    "m/RG65YNkEjnDh5Is39fmi/VxGnBRhKgO/gMVVwMRfLC30EKLIppkyvY+t5oln63iTk37mHocM0nH2XwfUOQ"
    "lZOWw3p/6dJ0BjybyRQyvaqqKuLxBEHQzOdHAr5922fc8zdDqKiOirxFixYda/vSvjghHctgubDWUhEXJl7p"
    "8+//epxPPgpPKWZolXt2yJAhhbGWlpa+I4CI4DgObckk+/fvZ+zYsQwbNpSLLrqInTt3Eot5vL29jdlf/bQX"
    "lxMFYzSeR4ngJucVpk2bVhjJV6N6wweVrQUCbN++PdJ/h3nz50W5vsbzFJ6ncV3VK933dRQklZDEIKCqqorZ"
    "s2cXAqnXX3+9TFDVC8mQMaaQ7k6ZMkWstRKGoSSTSamtrRVA4vH4GcXgXemu60o8Hs/lA6tWiYiItVbefPPN"
    "kjlJryVDJxNh06ZNIiIShqF88MEHMmzYsEIO39lve9p93y/MDcjChQtFRCSVSomIyM03f72QdfY5AbTWMmHC"
    "BGlra5NsNlvIDKdPny7AKVzwPK9kxteTHovFZNmyZSIikkwmRURk/YYNUQbp9YqUnXZlKL8uMHv2bJ577jnC"
    "0OI4OX19+OF/ZOmPlkJUJiteOhs7dgy+HzvFX58cuBSX1/Jt0KBBTJ8+nbp587jk4otJp9P4vs+2bduZNesr"
    "JJPJDqW5PrEBxT1f4Ljt1lulublZrLUSBIGIiMyYMUMAqaioEEBqampk48aN0traKqlUSlLptKS72Uu1F158"
    "UQYMGCBa617j/mlVoLjHYjEBZFJtrRw4cECy2ayEYShz5swRx3EEkKlXXy0NDQ3Sm+3jjz+Wu+66SwBRSvUq"
    "eGOMdDkUDoKARCLBu++9x+bNm1mwYEGUFQaEYciCBQt47LHHCnVAay3vvvtuBzeVL5ef/L34E6C1tZUPP/yQ"
    "LVu2sGnTJk6cOIHrur3j9s4kF7DWFjZFFAiTDbn33ntZuXJlYa2gsbGR+fPns3Xr1jPWVa01vu+XLa783gsi"
    "xRzIZrOsXbuWmlE1ZDIZPM/j1Vdfpa6ujsbGRjzPw1qhuwlbfsuNiGCt7TPw9HRfYDERakbVEAQBnufxxBNP"
    "cMMNN9DY2EgsFouek8LaYVe7tZYgCArrjn3ZNNDtwlpeJPMir5Ri8eLvs2jRIqy1eJ7XQU3O4pbRwOHy60+l"
    "W36xNJFIsH//fmbNmsWaNWvxfT+q9ljOgV3jgBw2wG+BEdEuaud0nsAYw6OPPopSipEjR/LII4/Q0NBALBY7"
    "V7iePwKkQf1WGWP+CnioO5ulc7uyw1NU4g/KzO6l5XmsS3q8XT6/ZG6t7QOR7w6obm9x7rBdXgP7RGRD0Tby"
    "LgdGQRD0kb6rbpilbhdkQkBFmPed5Udmen0De8kjMxrYq5RaEl0HZ9cJl15tAaAjrHujDSkIYKy1bymlBiml"
    "phYdm1O/R8PUzTm79R8SgXdFZG0QBCsLRwWLHnBE5JdKqWql1DXRzEHPVUJ1A1R3flNcWu/SyZC8xXdEZE0Y"
    "houj75YSbk+LyCatdRPwp0U2wXaP5KqPRV51Rc/zR4B0dHR2cRiGK8odnS3+sWOt3WmtfU4p5SulxgKJ3jGO"
    "UoaLPZ1aUf7orCjgcxGeNsbMy2az/1XM+dOR8hw4Pl/SQ6RBDoG8D/qVIDAvQKrT4/P/D3UL/bX1+v+OAAAA"
    "AElFTkSuQmCC"
)
rep(
    ".title .t{flex:1",
    ".title .ic{background:url(data:image/png;base64,"
    + MARK
    + ") center/contain no-repeat}\n.title .t{flex:1",
)
rep('<span class="ic">M</span>', '<span class="ic" aria-hidden="true"></span>')

# 왼쪽 메뉴 글자는 본문보다 작게. 글자 크기 옵션은 같이 따라간다 (#304)
rep(
    ".wrap,.menu{zoom:var(--fz,1)}",
    ".wrap{zoom:var(--fz,1)}.menu{zoom:calc(var(--fz,1)*.87)}",
)

# 한국어 화면은 한글 이름만, 영어 화면은 코드 이름을 보인다 (#304). 결과 파일의 값은 그대로다
rep(
    "<small>${VK[v]||v}</small><code>${v}</code></span>`;",
    '${LG==="ko"?`<small>${VK[v]||v}</small>`:`<code>${v}</code>`}</span>`;',
)
rep(
    '${WN[w[0]]?esc(WN[w[0]])+" ":""}<code>${esc(w[0])}</code>',
    '${LG==="ko"&&WN[w[0]]?esc(WN[w[0]]):`<code>${esc(w[0])}</code>`}',
)
rep(
    'title="${xo(i).warn.map(w=>w[0]).join(", ")}"',
    'title="${xo(i).warn.map(w=>LG==="ko"&&WN[w[0]]||w[0]).join(", ")}"',
)
rep("코드 이름은 옆에 같이 보인다", "코드 이름은 영어 화면에서만 보인다")

# 최대화하면 네모 버튼을 겹친 네모 2개로 (#312). 상태는 창이 알려 준다 (dashboard.WindowApi._on_state)
rep(
    '<rect x=".5" y=".5" width="9" height="9"/></svg></i><i class="x"',
    '<rect class="one" x=".5" y=".5" width="9" height="9"/><path class="two" d="M.5 2.5h7v7h-7zM2.5 2.5v-2h7v7h-2"/></svg></i><i class="x"',
)
rep(
    ".app .title{cursor:default}",
    ".app .title{cursor:default}.wc .two,.maxed .wc .one{display:none}.maxed .wc .two{display:inline}",
)
rep(
    ' $("wc").addEventListener("mousedown",e=>e.stopPropagation());',
    """ window.markerMaxed=v=>{document.documentElement.classList.toggle("maxed",v);document.querySelector('[data-wc="toggle_maximize"]').title=v?"원래 크기로":"최대화"};markerMaxed(false);
 $("wc").addEventListener("mousedown",e=>e.stopPropagation());""",
)

# "누가 봄 · LLM" 대신 한마디로, 채점기 이름(AI 채점 · 규칙 채점)과 같은 말로 (#304)
rep(
    'const JK={rule:"규칙",llm:"LLM",jev:"Jev"};',
    'const JK={rule:"규칙으로 채점",llm:"AI가 채점",jev:"Jev가 채점"};',
)
rep(
    "<span>누가 봄 · ${esc(JK[d[4]]||d[4])}</span>",
    "<span>${esc(JK[d[4]]||d[4])}</span>",
)
rep("<span>LLM이 채점한 답</span>", "<span>AI가 채점한 답</span>")
rep('ko:"LLM이 채점"', 'ko:"AI가 채점"')
rep('(llm?"LLM 채점"', '(llm?"AI 채점"')

rep('nm=r=>r.botVersions.join(", ")+', "nm=r=>botText(r)+")

# ── 비교를 파일로 저장 (#299): 화면이 짝지은 그대로 넘기고, compare_file.py가 compare.html 하나로 만든다
rep(
    "봇이나 채점기 중 하나만 바꿔요.</p></div></div>",
    '봇이나 채점기 중 하나만 바꿔요.</p></div><div class="acts"><button class="btn" type="button" id="cSave" disabled>파일로 저장</button></div></div>\n      <p class="cmpS" id="cSaveM" role="status">받는 사람은 MARKER 없이 브라우저로 열 수 있어요. 질문과 문서 내용이 그대로 들어가니 회사 밖으로 보낼 때는 조심해 주세요.</p>',
)
rep(
    ".mkkey[hidden]{display:none}\n",
    ".mkkey[hidden]{display:none}\n.cmpS{margin:12px 0 0;font-size:12.5px;line-height:1.5;color:var(--mute);overflow-wrap:anywhere}.btn:disabled{opacity:.4;cursor:default}\n",
)
rep(
    " A.disabled=B.disabled=runs.length<2;\n",
    " A.disabled=B.disabled=runs.length<2;cmpSaveBtn();\n",
)
rep(
    "function compareDraw(){",
    """const cmpSaveBtn=()=>{const R=DATA&&DATA.runs||[],a=R[+$("cA").value],b=R[+$("cB").value];$("cSave").disabled=!(window.pywebview&&window.pywebview.api)||R.length<2||!a||!b||!cmpJoin(a,b).length};
$("cSave").addEventListener("click",async()=>{const R=DATA.runs,a=R[+$("cA").value],b=R[+$("cB").value],m=$("cSaveM"),one=r=>({name:r.name,bot:botText(r),judge:r.markerVersion,modified:r.modified}),side=x=>({verdict:x.verdict,answer:x.answer,reason:x.reason});
 $("cSave").disabled=true;let r;try{r=await window.pywebview.api.save_compare({a:one(a),b:one(b),pairs:cmpJoin(a,b).map(([x,y])=>({id:y.id,type:y.type,question:y.question||x.question,gold:y.gold||x.gold,before:side(x),after:side(y)}))})}catch(e){r={ok:false,error:"저장하지 못했어요: "+e}}
 cmpSaveBtn();if(r)m.textContent=r.ok?"저장했어요: "+r.path+" · 질문과 문서 내용이 들어 있으니 회사 밖으로 보낼 때는 조심해 주세요.":r.error});
addEventListener("pywebviewready",()=>{if(!$("v-compare").hidden)cmpSaveBtn()});
function compareDraw(){cmpSaveBtn();""",
)

# 어두운 화면 색 (#310): 밝은 색을 반투명으로 깔면 검은 바탕과 섞여 탁해져서 섞이지 않는 색으로.
# 형광펜: 어두운 화면은 밝은 글자에 살짝 네온색을 아래쪽 30%만, 밝은 화면은 차분한 색을 아래쪽만 (12/23 조영동).
# 밝은 화면은 "좋아짐" 설명 색만 실제 칸에 맞춘다
rep(
    ".cmpS{margin:12px 0 0;",
    """:root:not([data-theme=light]) mark.mk{color:#f1f1ec;border-radius:0;padding:1px 0}:root:not([data-theme=light]) :is(mark.mk.miss,mark.mk.wrong){background:linear-gradient(transparent 70%,#e5304c 70%)}:root:not([data-theme=light]) :is(mark.mk.extra){background:linear-gradient(transparent 70%,#b08400 70%)}:root:not([data-theme=light]) :is(mark.mk.hit,mark.mk.right){background:linear-gradient(transparent 70%,#0f9f57 70%)}
:root[data-theme=light] mark.mk{border-radius:0;padding:1px 0 2px}
:root[data-theme=light] :is(mark.mk.miss,mark.mk.wrong){background:linear-gradient(transparent 55%,#f0b7b1 55%)}:root[data-theme=light] :is(mark.mk.extra){background:linear-gradient(transparent 55%,#ecd7a0 55%)}:root[data-theme=light] :is(mark.mk.hit,mark.mk.right){background:linear-gradient(transparent 55%,#b3dcc2 55%)}
.side2 .lb{gap:4px 12px;flex-wrap:wrap}.side2 .lb>span:first-child{overflow-wrap:anywhere}
.cmpS{margin:12px 0 0;""",
)

# 비교 화면의 질문 번호: 네모 칸 대신 숫자에 형광펜을 긋는다 (12/24 조영동, #318)
rep(
    ":root[data-theme=light] .cm td.hit,:root[data-theme=light] .qgrid button.b{",
    ":root[data-theme=light] .cm td.hit{",
)
rep(
    ".cmpS{margin:12px 0 0;",
    """/* 질문 번호 = 숫자에 형광펜 */
:root{--mkr:rgba(229,48,76,.6);--mkg:rgba(15,159,87,.6)}:root[data-theme=light]{--mkr:rgba(240,183,177,.75);--mkg:rgba(179,220,194,.8)}
.qgrid{grid-template-columns:repeat(auto-fill,minmax(44px,1fr));gap:6px 4px}
.qgrid button,.qgrid button:is(.b,.w,.g,.sb){position:relative;isolation:isolate;aspect-ratio:auto;height:38px;border:0;border-radius:0;background:none;font-size:15px;color:var(--dim)}
.qgrid button:is(.b,.w){color:var(--ink)}.qgrid button.sb{color:var(--red)}
.qgrid button:is(.b,.w)::before{content:"";position:absolute;z-index:-1;left:50%;top:22px;width:28px;height:6px;margin-left:-14px;transform:rotate(-3deg) skewX(-14deg);background:var(--mkr)}.qgrid button.b::before{background:var(--mkg)}
.qgrid button:hover{color:var(--ink)}.qgrid button:not(.b,.w,.g,.sb){text-decoration:underline dotted;text-underline-offset:4px}
.qgrid button[aria-pressed=true]{outline:0;color:var(--ink);font-size:20px;font-weight:700}
.qgrid button:focus-visible{outline:2px solid var(--ink);outline-offset:-2px}
.key em::before{display:none}.key em:is(.b,.w){color:var(--ink);padding:0 2px;background:linear-gradient(transparent 70%,var(--mkr) 70%)}.key em.b{background:linear-gradient(transparent 70%,var(--mkg) 70%)}.key em.sb{color:var(--red)}.key em:not(.b,.w,.g,.sb){text-decoration:underline dotted;text-underline-offset:4px}
.cmpS{margin:12px 0 0;""",
)

# 비교 화면만: 부제목 · 설명 문장을 네모 "?" 하나에 모아 제목 아래 선 바로 밑 오른쪽에 (12/24 조영동, #318)
rep(
    "<p>공정한 비교는 하나만 바꿔요. 질문은 같게 두고, 봇이나 채점기 중 하나만 바꿔요.</p>",
    "",
)
rep(
    '      <p class="cmpS" id="cSaveM" role="status">받는 사람은 MARKER 없이 브라우저로 열 수 있어요. 질문과 문서 내용이 그대로 들어가니 회사 밖으로 보낼 때는 조심해 주세요.</p>',
    """      <div class="tqr"><span class="tq"><button type="button" aria-label="이 화면 설명" aria-describedby="tCmp">?</button><span class="tip" role="tooltip" id="tCmp">
       <span class="tl"><b>비교하는 법</b>같은 시험지로 돌린 결과 두 개를 골라요. 봇이나 채점기 중 하나만 바꿔야 공정해요.</span>
       <span class="tl"><b>질문마다 보기</b>번호를 누르면 이전 답과 이후 답이 나란히 나와요.</span>
       <span class="tl" id="tSave"><b>파일로 저장</b>받는 사람은 MARKER 없이 브라우저로 열 수 있어요. 질문과 문서 내용이 그대로 들어가니 회사 밖으로 보낼 때는 조심해 주세요.</span></span></span></div>
      <p class="cmpS" id="cSaveM" role="status"></p>""",
)
rep('id="cSave" disabled>', 'id="cSave" disabled aria-describedby="tSave">')
rep(
    """<p class="cmpH">같은 시험지로 돌린 결과 두 개를 고르면 문항마다 좋아졌는지 나빠졌는지 보여요. "질문마다 보기"의 번호를 누르면 이전 답과 이후 답이 나란히 나와요.</p>""",
    "",
)
rep(
    ".cmpS{margin:12px 0 0;",
    """.tqr{position:relative;z-index:30;height:0}.tq{position:absolute;right:0;top:8px}
.tq>button{all:unset;box-sizing:border-box;cursor:help;width:18px;height:18px;display:grid;place-items:center;border:1px solid var(--dim);border-radius:2px;font:600 11px/1 var(--ff);color:var(--mute)}
.tq>button:hover,.tq>button:focus-visible{background:var(--ink);border-color:var(--ink);color:var(--bg)}.tq>button:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.tq>.tip{position:absolute;top:100%;right:0;margin:8px 0 0;width:320px;padding:12px 14px;background:var(--ink);color:var(--bg);border-radius:2px;font:400 12.5px/1.55 var(--ff);word-break:keep-all;display:none;pointer-events:none}
.tq:hover>.tip,.tq:focus-within>.tip{display:block}.tq.off>.tip{display:none}.tl{display:block}.tl+.tl{margin-top:9px}.tl b{display:block;font-weight:600}
.cmpS:empty{display:none}.cmpS{margin:12px 0 0;""",
)
rep(
    "/* pywebview 창 제목줄 · 크기 조절 */",
    """/* 네모 "?" 설명은 Esc로 닫고, 다시 올리면 뜬다 */
document.addEventListener("keydown",e=>{if(e.key==="Escape")document.querySelectorAll(".tq:hover,.tq:focus-within").forEach(q=>q.classList.add("off"))});
document.querySelectorAll(".tq").forEach(q=>["mouseleave","focusout"].forEach(n=>q.addEventListener(n,()=>q.classList.remove("off"))));
/* pywebview 창 제목줄 · 크기 조절 */""",
)

# 문서 목록: 읽기 완료 = 초록 점 + 진한 글씨, 읽기 전 = 빈 점 + 흐린 글씨. OCR 딱지는 띄운다 (12/24 조영동, #318)
rep(
    ".cmpS:empty{display:none}",
    """.dlist .st.okk{color:var(--ink)}.dlist .st.okk::before{background:var(--lime)}.dlist .st:not(.okk,.fail){color:var(--dim)}.dlist .st:not(.okk,.fail)::before{box-sizing:border-box;background:none;border:1.5px solid var(--dim)}.dlist .st+.ocr{margin-left:18px}
.cmpS:empty{display:none}""",
)

# 시험지: 표가 창 밖으로 잘리지 않게 하고, 긴 글은 네 줄까지. 줄을 누르면 창으로 전부 보여 준다 (12/24 조영동, #318)
rep(
    ".cmpS:empty{display:none}",
    """#v-questions{container-type:inline-size}#v-questions .qsgrid{grid-template-columns:minmax(0,1fr)}#v-questions .qsets{grid-template-columns:repeat(auto-fill,minmax(220px,1fr))}#v-questions .qsets b,#qsMeta{overflow-wrap:anywhere}
@container(min-width:1080px){#v-questions .qsgrid{grid-template-columns:220px minmax(0,1fr)}#v-questions .qsets{grid-template-columns:none}}
.qtab{table-layout:fixed}.qtab td{vertical-align:middle}.qtab td.exp{vertical-align:top}.qtab th,.qtab td{padding-right:18px;overflow-wrap:anywhere}.qtab td:first-child,.qtab th:first-child{width:76px}.qtab td:nth-child(2),.qtab th:nth-child(2){width:32%;max-width:none}.qtab td:nth-child(3),.qtab th:nth-child(3){width:86px;white-space:normal}.qtab th:nth-child(5),.qtab td:nth-child(5){width:130px}.qtab th:last-child,.qtab td:last-child{width:52px;padding-right:8px;text-align:right}.qtab td:last-child{font-size:26px;line-height:1;color:var(--dim)}
@container(max-width:760px){.qtab :is(th,td):is(:nth-child(3),:nth-child(5)){display:none}}
.qtab tbody tr[data-i]{cursor:pointer}.qtab tbody tr[data-i]:hover td:last-child{color:var(--ink)}
.qtab .cl4{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:4;overflow:hidden}.qtab td>button{all:unset;cursor:pointer;display:block;width:100%}.qtab td>button:focus-visible{outline:2px solid var(--ink);outline-offset:4px}.qtab .gn{display:block;margin-top:6px;font-size:12px;color:var(--dim)}
#qwin .dlg{width:min(680px,100%);height:auto;max-height:100%;min-height:0;grid-template-rows:auto minmax(0,1fr);outline:0}
.qwh{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:16px 16px 0 32px;font-size:calc(12.5px*var(--fz,1));color:var(--dim)}.qwh .x:hover{color:var(--ink)}.qwh .x:focus-visible{outline:2px solid var(--ink);outline-offset:-3px}
.qdb{overflow:auto;padding:8px 32px 32px;font-size:calc(14px*var(--fz,1));line-height:1.75;overflow-wrap:anywhere;word-break:keep-all;user-select:text}.qdb:focus-visible{outline:2px solid var(--hair2);outline-offset:-2px}
.qdb h2{margin:0;padding-bottom:22px;border-bottom:1px solid var(--hair);font-size:1.45em;font-weight:700;line-height:1.45;letter-spacing:-.01em;white-space:pre-wrap}.qdb p{margin:22px 0 0;white-space:pre-wrap}
.qdb mark{-webkit-box-decoration-break:clone;box-decoration-break:clone}
.qdb h3{margin:24px 0 6px;font-size:.86em;font-weight:600;color:var(--mute)}.qdb ul{margin:0;padding-left:1.2em;font-size:.94em}.qdb li+li{margin-top:4px}.qdb .src{margin-top:28px;font-size:.86em;color:var(--dim)}
.cmpS:empty{display:none}""",
)
rep(
    '  <div class="scrim" id="opt" hidden>',
    """  <div class="scrim" id="qwin" hidden>
   <div class="dlg" role="dialog" aria-modal="true" aria-labelledby="qwinQ" tabindex="-1">
    <div class="qwh"><span id="qwinT"></span><button type="button" class="x" id="qwinX" aria-label="닫기">✕</button></div>
    <div class="qdb" id="qwinB" tabindex="0" role="region" aria-labelledby="qwinQ"></div>
   </div>
  </div>
  <div class="scrim" id="opt" hidden>""",
)
rep(
    """<th>정답 <span style="font-weight:400;color:var(--dim);margin-left:8px">● 필수 · ○ 곁가지</span></th><th class="r">근거</th></tr>`;""",
    """<th>정답</th><th>근거</th><th></th></tr>`;qvis=vis;""",
)
rep(
    """$("qrows").innerHTML=vis.map(r=>`<tr><td class="mono" style="color:var(--mute)">${esc(r.id)}</td><td>${esc(r.text||"")}</td>""",
    """$("qrows").innerHTML=vis.map((r,i)=>`<tr data-i="${i}"><td class="mono" style="color:var(--mute)">${esc(r.id)}</td><td><button type="button" aria-haspopup="dialog"><span class="cl4">${esc(r.text||"")}</span></button></td>""",
)
rep(
    """<td class="exp">${r.gold?esc(r.gold):r.type==="trap"?"문서에 없음. 없다고 답해야 함.":"—"}${r.facts.length?`<div class="gf" title="goldFacts">${r.facts.map(g=>`<i class="${g[1]?"core":"side"}">${esc(g[0])}</i>`).join("")}</div>`:""}</td><td class="r mono" style="color:var(--mute)">${r.pages.length?esc((r.source?r.source+" · ":"")+r.pages.map(PGL).join(", ")):"—"}</td></tr>`).join("")};""",
    """<td class="exp"><span class="cl4">${esc(goldT(r))}</span>${r.facts.length?`<span class="gn">${factN(r)}</span>`:""}</td><td style="color:var(--mute)"><span class="cl4">${esc(srcT(r))}</span></td><td aria-hidden="true">›</td></tr>`).join("")};
 const goldT=r=>r.gold||(r.type==="trap"?"문서에 없음. 없다고 답해야 함.":"—"),srcT=r=>[r.source,r.pages.map(PGL).join(", ")].filter(Boolean).join(" · ")||"—";
 const factN=r=>{const n=r.facts.filter(g=>g[1]).length,m=r.facts.length-n;return[n&&"필수 "+n,m&&"곁가지 "+m].filter(Boolean).join(" · ")};
 /* 줄을 누르면 질문 · 정답 · 근거를 줄이지 않고 창으로 */
 let qvis=[],qfrom=null;const qd=$("qwin"),qdClose=()=>{if(qd.hidden)return;qd.hidden=true;getSelection().removeAllRanges();if(qfrom&&qfrom.isConnected)qfrom.focus()};
 $("qrows").addEventListener("click",e=>{const tr=e.target.closest("tr[data-i]");if(!tr||String(getSelection()))return;const r=qvis[+tr.dataset.i],ul=(h,k)=>{const g=r.facts.filter(f=>f[1]===k);return g.length?`<h3>${h}</h3><ul>${g.map(f=>`<li>${esc(f[0])}</li>`).join("")}</ul>`:""};
  $("qwinT").textContent=[r.id,TYK[r.type]||r.kind||r.type].filter(Boolean).join(" · ");
  /* 정답 글에 그대로 있는 필수 문장은 형광펜. 하나라도 말이 다르면 필수 목록도 보여 준다 */
  const g=goldT(r),need=r.facts.filter(f=>f[1]).map(f=>f[0]).filter(Boolean),inAll=need.length>0&&need.every(x=>g.includes(x));
  const on=Array(g.length).fill(false);need.forEach(x=>{for(let i=g.indexOf(x);i>=0;i=g.indexOf(x,i+x.length))on.fill(true,i,i+x.length)});
  let h="",i=0;while(i<g.length){let j=i;while(j<g.length&&on[j]===on[i])j++;const t=esc(g.slice(i,j));h+=on[i]?`<mark class="mk hit" title="필수">${t}</mark>`:t;i=j}
  const src=srcT(r);$("qwinB").innerHTML=`<h2 id="qwinQ">${esc(r.text||"")}</h2><p>${h}</p>${inAll?"":ul("필수",true)}${ul("곁가지",false)}${src==="—"?"":`<div class="src">${esc(src)}</div>`}`;
  qfrom=tr.querySelector("button");qd.hidden=false;$("qwinB").scrollTop=0;qd.querySelector(".dlg").focus()});
 $("qwinX").addEventListener("click",qdClose);qd.addEventListener("mousedown",e=>{if(e.target===qd){e.preventDefault();qdClose()}});addEventListener("hashchange",()=>{qd.hidden=true});
 qd.addEventListener("keydown",e=>{if(e.key==="Escape"){e.stopPropagation();qdClose()}else if(e.key==="Tab"){e.preventDefault();$(document.activeElement===$("qwinX")?"qwinB":"qwinX").focus()}});""",
)

# 비교: 선택칸 아래 줄은 바뀐 것만. 선택칸 화살표는 안쪽으로 (12/24 조영동, #318)
rep(
    """ $("fair").innerHTML=`<span>질문 <b>${sameQ?"같음":"겹치는 문항 "+same+"개"}</b>${sameQ?" ✓":""}</span><span>채점기 <b>${judgeTag(a.markerVersion)} ${sameJ?"=":"→"} ${judgeTag(b.markerVersion)}</b>${sameJ?" ✓":""}</span><span>봇 <b>${esc(botText(a))} ${sameBot?"=":"→"} ${esc(botText(b))}</b>${sameBot?" ✓":""}</span>`
  +(changed.length>1?'<span class="bad">봇과 채점기가 둘 다 바뀌어서 무엇 때문에 달라졌는지 알 수 없어요. 하나만 바꿔서 다시 돌려 주세요.</span>':changed.length?`<span>바뀐 것 <b>${changed[0]}만</b></span>`:"");
""",
    """ const what=changed.length>1?'<span class="bad">봇과 채점기가 둘 다 바뀌어서, 점수가 왜 달라졌는지 알 수 없어요</span>'
  :!changed.length?"<span>봇과 채점기가 같아요</span>":`<span>${changed[0]}만 바뀜 · <b>${sameJ?`${esc(botText(a))} → ${esc(botText(b))}`:`${judgeTag(a.markerVersion)} → ${judgeTag(b.markerVersion)}`}</b></span>`;
 $("fair").innerHTML=!same?'<span class="bad">시험지가 달라요</span>':what+(sameQ?"":`<span>겹치는 질문 ${same}개만 비교해요</span>`);
""",
)
rep(
    ".cmpS:empty{display:none}",
    """/* 선택칸: 화살표를 테두리에서 띄우고 모든 화면에서 같게 */
:is(.pick,.orow,.rej,.form,.askbar) select{appearance:none;-webkit-appearance:none;padding-right:38px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%239a9a95' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 15px center;background-size:13px}
.cmpS:empty{display:none}""",
)

# 결과: 봇 이름은 위쪽 "봇" 칸에 한 번만. 한 결과에 봇이 여럿일 때만 문항마다 적는다 (12/24 조영동, #318)
rep(
    '[TYK[d[1]]||d[1],it.bot].filter(Boolean).join(" · ")',
    '[TYK[d[1]]||d[1],Object.values(IT).some(x=>x&&x.bot!==it.bot)&&it.bot].filter(Boolean).join(" · ")',
)

# 결과 위쪽 칸: 긴 파일 이름이 옆 칸으로 넘치지 않게 줄을 바꾼다 (12/24 조영동, #318)
rep(
    ".cmpS:empty{display:none}",
    "#v-results dd{overflow-wrap:anywhere}.cmpS:empty{display:none}",
)

# 직접 묻기: 예시 질문은 입력칸만 채운다(묻는 건 버튼으로). 오류는 쉬운 말 + 자세히 (12/24 조영동, #318)
rep(
    'if(b){$("askq").value=b.textContent;$("askf").requestSubmit()}',
    'if(b){$("askq").value=b.textContent;$("askq").focus()}',
)
rep(
    '$("askout").innerHTML=`<p class="smsg bad">${esc(r.error)}</p>`;return}',
    '$("askout").innerHTML=`<div class="askerr"><p class="smsg bad">${esc(r.error)}</p>${r.detail?`<details><summary>자세히</summary><p>${esc(r.detail)}</p></details>`:""}</div>`;return}',
)
rep(
    ".cmpS:empty{display:none}",
    """#askout{margin-top:24px}#askout:empty{margin:0}.askerr details{margin-top:8px;font-size:12.5px;color:var(--mute)}.askerr summary{cursor:pointer;width:max-content}.askerr details p{margin:6px 0 0;overflow-wrap:anywhere}
.cmpS:empty{display:none}""",
)

# 큰 글자 줄이기: 글자 크기 16을 고르면 제목 24 · 숫자 27 · 질문 17로 보인다 (화면 전체가 16/14배라 여기 값은 더 작다)
rep(
    ".ph1 h1{margin:0;font-size:clamp(28px,2.6vw,38px);font-weight:500;letter-spacing:-.025em;line-height:1}",
    ".ph1 h1{margin:0;font-size:21px;font-weight:600;letter-spacing:-.02em;line-height:1.25;overflow-wrap:anywhere}",
)
rep(
    ".nums b{display:block;font-size:clamp(28px,2.6vw,40px);",
    ".nums b{display:block;font-size:24px;",
)
rep(".mini b{display:block;font-size:30px;", ".mini b{display:block;font-size:24px;")
rep(".rcl b{font-size:38px;", ".rcl b{font-size:24px;")
rep(".rch h2{margin:0;font-size:24px;", ".rch h2{margin:0;font-size:18px;")
rep(
    ".rcl h3{margin:10px 0 6px;font-size:17px;",
    ".rcl h3{margin:10px 0 6px;font-size:15px;",
)
rep(
    ".rb .rq .q,.fi>div>p:first-child{font-size:18px;",
    ".rb .rq .q,.fi>div>p:first-child{font-size:15px;",
)
# 실시간의 문항 번호(T-PUB-W1-38)가 한 줄에 들어가게
rep(
    ".fi{display:grid;grid-template-columns:52px minmax(0,1fr) 168px;",
    ".fi{display:grid;grid-template-columns:88px minmax(0,1fr) 168px;",
)
rep(
    ".ri{display:grid;grid-template-columns:64px minmax(0,1fr) 168px;",
    ".ri{display:grid;grid-template-columns:88px minmax(0,1fr) 168px;",
)
rep(".ri .id,.fi .id{line-height:26px}", ".ri .id,.fi .id{line-height:22px}")

# 질문이 주인공: 질문은 키우고, 종류 · 되묻기 딱지는 작고 흐리게 (16을 고르면 질문 20 · 딱지 12)
rep(
    ".rb .rq .q,.fi>div>p:first-child{font-size:15px;font-weight:600;line-height:1.45;color:var(--ink)}",
    ".rb .rq .q,.fi>div>p:first-child{font-size:17.5px;font-weight:600;line-height:1.4;color:var(--ink)}",
)
rep(".ri .id,.fi .id{line-height:22px}", ".ri .id,.fi .id{line-height:25px}")
rep(
    ".rb .rs{margin:3px 0 8px}",
    ".rb .rs{margin:3px 0 12px;font-size:10.5px}.rs .cq{font-size:10px;line-height:14px;padding:0 5px;color:var(--dim);border-color:var(--hair)}.fi>div>p:first-child{margin-bottom:8px}.fi .tm{display:block;margin-top:4px;font-size:12px;color:var(--dim)}",
)
# 걸린 시간: 문항마다 봇 · 채점, 묻는 중이면 지금까지, 위에는 전체
rep(
    'const FKT={wait:"채점 중…"',
    """const dur=s=>s==null?"":s<10?Math.round(s*10)/10+"초":s<60?Math.round(s)+"초":Math.floor(Math.round(s)/60)+"분"+(Math.round(s)%60?" "+Math.round(s)%60+"초":"");
const took=x=>[x.botLatencyMs!=null&&"봇 "+dur(x.botLatencyMs/1000),x.seconds!=null&&"채점 "+dur(x.seconds)].filter(Boolean).join(" · ");
const FKT={wait:"채점 중…\"""",
)
rep(
    ":vtag(x.verdict)}</div>`}",
    ':vtag(x.verdict)}${took(x)?`<span class="tm">${took(x)}</span>`:""}</div>`}',
)
rep(
    '<span class="wait">봇에 묻는 중…</span>',
    '<span class="wait">봇에 묻는 중…${st.currentSeconds!=null?" "+dur(Math.floor(st.currentSeconds)):""}</span>',
)
rep(
    '${cost?" · 비용 $"+cost.toFixed(4):""}`',
    '${cost?" · 비용 $"+cost.toFixed(4):""}${st.elapsed!=null?" · "+(run?"지금까지 ":"걸린 시간 ")+dur(Math.floor(st.elapsed)):""}`',
)
rep(
    "<span>${esc(JK[d[4]]||d[4])}</span>${H[i]",
    '<span>${esc(JK[d[4]]||d[4])}</span>${took(it)?`<span>${took(it)}</span>`:""}${H[i]',
)
rep(
    '$("rDone").textContent=`${r.file} · 답 ${s.n}개 · ${r.modified||""}`;',
    '$("rDone").textContent=`${r.file} · 답 ${s.n}개 · ${r.modified||""}${r.times?` · 걸린 시간 ${dur(r.times.totalSeconds)} (봇 ${dur(r.times.botSeconds)} · 채점 ${dur(r.times.judgeSeconds)} · 그 밖 ${dur(r.times.otherSeconds)})`:""}`;',
)

# 윈도 창 기능 살리기 (#330): 제목줄은 윈도의 진짜 제목 줄처럼(app-region), 가장자리는 여덟 곳 모두. 맥 · 옛 WebView2는 전처럼
rep(
    ".app:not(.framed) .rz{display:none}",
    ".app:not(.framed) .rz{display:none}.app .title{-webkit-app-region:drag}.app .title .wc,.app .rz{-webkit-app-region:no-drag}.rz-l,.rz-t,.rz-tl,.rz-tr,.rz-bl{display:none}.app.nf .rz{display:block}.app.nf.maxed .rz{display:none}.rz-l{top:0;left:0;width:6px;height:100%;cursor:ew-resize}.rz-t{top:0;left:0;height:5px;width:100%;cursor:ns-resize}.rz-tl,.rz-tr,.rz-bl{width:14px;height:14px}.rz-tl{top:0;left:0;width:10px;height:10px;cursor:nwse-resize}.rz-tr{top:0;right:0;width:8px;height:8px;cursor:nesw-resize}.rz-bl{left:0;bottom:0;cursor:nesw-resize}",
)
rep(
    '<i class="rz rz-c" data-rz="c"></i>',
    '<i class="rz rz-l" data-rz="l"></i><i class="rz rz-t" data-rz="t"></i><i class="rz rz-c" data-rz="c"></i><i class="rz rz-tl" data-rz="tl"></i><i class="rz rz-tr" data-rz="tr"></i><i class="rz rz-bl" data-rz="bl"></i>',
)
rep(
    'document.documentElement.classList.add("framed");',
    'document.documentElement.classList.add("framed");let nf=false;api.native_frame().then(v=>{nf=v;document.documentElement.classList.toggle("nf",v)});',
)
rep(
    'h.addEventListener("pointerdown",e=>{e.preventDefault();h.setPointerCapture(e.pointerId);',
    'h.addEventListener("pointerdown",e=>{e.preventDefault();if(e.button)return;if(nf){api.drag_edge(h.dataset.rz);return}h.setPointerCapture(e.pointerId);',
)

# ── #332 화면 다듬기 ──
# 결과: 위쪽 빈칸을 줄이고, 설정 6칸 + 숫자 6칸 두 줄을 "설정 한 줄(글) + 숫자 한 줄"로. 질문 수 · LLM 키는 다른 자리에 이미 나와서 뺀다
rep(
    ".app .wrap{padding-top:clamp(24px,8vh,96px)}.app .brand{padding:6px 8px 12px}.app .menu{margin-top:max(0px,calc(clamp(24px,8vh,96px) - 25.5px))}",
    ".app .wrap{padding-top:0}.app .brand{padding:6px 8px 12px}.app .menu{margin-top:0}",
)
rep_re(
    r'      <dl class="setup" id="rSetup"></dl>\n      <section class="nums six".*?</section>\n',
    """      <section class="nums six" aria-label="결과 요약">
        <div class="w"><span>오답</span><b id="rWrong">–</b></div>
        <div title="사람 라벨과 견줄 때는 틀림으로 세요"><span>부분</span><b id="rPart">–</b></div>
        <div><span>AI가 채점</span><b id="rEsc">–</b></div>
        <div><span>채점 실패</span><b id="rFail">–</b></div>
        <div><span>답당 채점</span><b id="rSec">–</b></div>
        <div><span>비용</span><b id="rCost">–</b></div>
      </section>
""",
)
rep('<p id="rDone">–</p></div>', '<p id="rDone">–</p><p id="rSetup"></p></div>')
rep_re(
    r' \$\("rSetup"\)\.innerHTML=`<div><dt>봇</dt>.*?</dd></div>`;\n',
    """ $("rSetup").innerHTML=[`<b>${esc(r.bots.join(", "))}</b>`,judgeTag(r.markerVersion),esc(st.model||""),...[st.reasoning_effort&&"effort "+st.reasoning_effort,st.prompt,st.grep].filter(Boolean).map(x=>`<span class="mono">${esc(x)}</span>`),st.mixed&&'<span class="bad">설정이 섞임</span>'].filter(Boolean).join(" · ");
""",
)
rep(
    '$("rCost").textContent=usdx(s.costPerAnswerUsd);',
    '$("rCost").innerHTML=usdx(s.costTotalUsd)+(s.costTotalUsd==null?"":`<s>답당 ${usdx(s.costPerAnswerUsd)}${s.costComplete?"":" · 일부 모름"}</s>`);',
)
# 오답이 0이면 회색, 1개부터 빨강 (결과 · 실시간)
rep(
    ".nums .w b{color:var(--red)}",
    ".nums .w b{color:var(--red)}.nums .w.zero b{color:var(--mute)}",
)
rep(
    '$("rWrong").innerHTML=s.wrong+"<s>/"+s.n+"</s>";',
    '$("rWrong").innerHTML=s.wrong+"<s>/"+s.n+"</s>";$("rWrong").parentElement.classList.toggle("zero",!s.wrong);',
)
rep('<div class="w"><b id="nWrong">', '<div class="w zero"><b id="nWrong">')
rep(
    '$("nWrong").textContent=c.bad;',
    '$("nWrong").textContent=c.bad;$("nWrong").parentElement.classList.toggle("zero",!c.bad);',
)
rep("파일로 내보내기 (JSON)", "파일로 내보내기 (준비 중)")
# 비교: 오답이 준 것(-3)에 오르는 화살표가 붙어 헷갈린다. 좋아짐 · 나빠짐은 색으로만
rep('${good?" ↗":d?" ↘":""}', "")
# 검사 목록: 모두 같은 값인 "답 파일" 칸을 빼고, 숫자와 날짜는 한 줄로
rep("<th>답 파일</th>", "")
rep('<td class="mono">${esc(DATA.answersFile||"–")}</td>', "")
rep('<td colspan="9">아직 검사가', '<td colspan="8">아직 검사가')
# 새 검사: 봇 설정 파일 경로는 대소문자 그대로
rep(
    "color:var(--dim);text-transform:uppercase;letter-spacing:.06em;margin-bottom:6px;display:flex;justify-content:space-between}\n.form label",
    "color:var(--dim);margin-bottom:6px;display:flex;justify-content:space-between}\n.form label",
)
# 색: 흐린 글씨(--dim)는 세 테마 모두 대비 4.5:1 이상. 어두운 테마는 칸을 배경보다 한 단계씩 밝게
rep(
    "--bg:#121312;--bg2:#171917;--bg3:#1d1f1c;--ink:#ecece8;--mute:#9a9a95;--dim:#6b6b68;--hair:#2a2c29;--hair2:#353833;",
    "--bg:#121312;--bg2:#1b1d1b;--bg3:#252825;--ink:#ecece8;--mute:#a8a8a3;--dim:#8f8f8a;--hair:#2f322e;--hair2:#40443e;--good:#5fc98f;",
)
rep("--side:#0f100f;", "--side:#0c0d0c;")
rep(
    "--bg3:#d9d8d1;--ink:#141414;--mute:#5d5d58;--dim:#85857f;",
    "--bg3:#d9d8d1;--ink:#141414;--mute:#4b4b47;--dim:#5e5e59;--good:#1a6d44;",
)
rep(
    ":root[data-theme=darkplus]{--bg:#1e1e1e;--bg2:#252526;--bg3:#2d2d2d;--side:#181818;--hair:#333;--hair2:#3c3c3c;",
    ":root[data-theme=darkplus]{--bg:#1e1e1e;--bg2:#282829;--bg3:#333334;--side:#181818;--hair:#3a3a3b;--hair2:#4a4a4b;--mute:#b0b0ab;--dim:#9b9b97;",
)
rep(".chip em{font-style:normal;opacity:.6;", ".chip em{font-style:normal;opacity:.85;")
# 형광 연두(--lime)는 버튼 · 지금 메뉴 · 로고 · 키보드 초점에만. "정답" · "설정됨" · 진행 표시는 다른 초록(--good)
for old in (
    ".menu a .dot{width:6px;height:6px;border-radius:50%;background:var(--lime)",
    ".side .foot .ok{color:var(--lime)}",
    ".live i{width:7px;height:7px;background:var(--lime)",
    ".prog .bar i{display:block;height:100%;width:0;background:var(--lime)",
    ".tbl tr.cur td:first-child{box-shadow:inset 2px 0 0 var(--lime)",
    ".st.run{color:var(--lime)}.st.run::before{background:var(--lime)",
    ".keyrow .ok{color:var(--lime)}",
    "\n.ok{color:var(--lime)}",
    ".v-good{color:var(--lime)}",
    ".pinfo.following{color:var(--lime)}",
    ".up{color:var(--lime)}.dn",
    ".tres.ok{color:var(--lime)}",
    "pre .k{color:var(--lime)}",
    ".turn.m span{color:var(--lime)}",
    "vertical-align:1px;color:var(--lime)}",
    "border:1px solid var(--lime);color:var(--lime);margin-left:6px}",
    ".chg ins{color:var(--lime);",
    ".lvfol input{accent-color:var(--lime)",
    "margin-right:7px;border-radius:50%;background:var(--lime)",
    ".go:hover{text-decoration-color:var(--lime)}",
    "flex:none;accent-color:var(--lime)",
    ".dlist .st.okk::before{background:var(--lime)}",
):
    rep(old, old.replace("--lime", "--good"))
for old in (
    "0%{box-shadow:0 0 0 0 rgba(198,244,50,.5)}",
    "70%{box-shadow:0 0 0 6px rgba(198,244,50,0)}",
    "100%{box-shadow:0 0 0 0 rgba(198,244,50,0)}",
    ".qgrid button.b{background:rgba(198,244,50,.16);border-color:rgba(198,244,50,.5)",
    ".key em.b::before{background:rgba(198,244,50,.3)",
    ".cm td.hit{background:rgba(198,244,50,.09)}",
    ".qtab tr.added td{background:rgba(198,244,50,.06)}",
):
    rep(old, old.replace("198,244,50", "95,201,143"))
rep(":root[data-theme=light] .up,:root[data-theme=light] .chg ins{color:#1F7A4D}\n", "")
# 결과 화면의 글자 크기는 21 · 17.5 · 15 · 13.5 · 12 · 10.5 여섯 가지만
rep(
    "#v-results.none>:not(.ph1),#v-results.none .acts{display:none}",
    """#v-results.none>:not(.ph1),#v-results.none .acts,#v-results.none #rSetup{display:none}
#v-results .ph1{padding:18px 0 14px}#v-results .ph1 p{font-size:13.5px;margin-top:6px}#rSetup b{font-weight:500;color:var(--ink)}#rSetup .mono,#v-results .jno{font-size:12px}
#v-results .nums.six{display:flex;flex-wrap:wrap;gap:4px 26px;padding:10px 0}#v-results .nums.six>div{display:flex;align-items:baseline;gap:7px;padding:0;border:0;white-space:nowrap}
#v-results .nums.six span{margin:0;font-size:12px}#v-results .nums.six b{font-size:15px;font-weight:500;letter-spacing:0}#v-results .nums.six b s{font-size:12px;font-weight:400;margin-left:3px}
#v-results .grid2{margin-top:16px}#v-results .chip,#v-results .mkkey,#v-results .note,#v-results .pg,#v-results .tag .bk,#v-results .cm,#v-results .rp span,#v-results .rp .runs2,#v-results .types .tv s{font-size:12px}
#v-results .btn,#v-results .tbtn,#v-results .types .ty,#v-results .types .tv b{font-size:13.5px}#v-results .cm td,#v-results .rp b{font-size:21px}#v-results .cm td small{font-size:12px}#v-results .rs .cq,#v-results .rs .warn{font-size:10.5px}
#v-checks .tbl .r{white-space:nowrap}#v-checks .tbl th{white-space:nowrap}""",
)

# 새 검사: 시작 버튼 줄은 스크롤과 상관없이 창 아래에 늘 보인다. 시작 못 한 까닭(sMsg)도 버튼 옆에 있어야 안 가려진다
rep(
    '<div class="cmd" id="sCmd"></div></div>',
    '<div class="cmd" id="sCmd"></div><p class="smsg" id="sMsg" role="status"></p></div>',
)
rep(
    '        <p class="smsg" id="sMsg" role="status"></p><pre class="slog"',
    '        <pre class="slog"',
)
rep(
    "\n.app #v-todo{padding-left:32px}",
    "\n#v-setup .submit{position:sticky;bottom:0;z-index:2;background:var(--bg);padding:12px 0}#v-setup .submit>div{min-width:0}#v-setup .cmd{overflow-wrap:anywhere}#v-setup .submit .btn{flex:none}#v-setup .submit .smsg:not(:empty){margin-top:6px}#v-setup .submit .smsg:not(.bad){color:var(--ink)}#v-setup{padding-bottom:16px}"
    "\n.app #v-todo{padding-left:32px}",
)

# 채점기는 이름만 ("AI 채점"). m2 같은 번호는 쓰는 사람이 모르는 말이라 뺀다. 그대로 돌아가는 명령 줄의 --judge m2만 남긴다
rep(
    'judgeText=v=>judgeOf(v).label?judgeName(v)+" ("+v+")":v,judgeTag=v=>esc(judgeName(v))+(judgeOf(v).label?` <small class="jno">${esc(v)}</small>`:"");',
    "judgeText=judgeName,judgeTag=v=>esc(judgeName(v));",
)
rep(
    '$("sJudgeH").innerHTML=esc(judgeOf(j).note||"")+` <span class="jno">${esc(j)}</span>`;',
    '$("sJudgeH").textContent=judgeOf(j).note||"";',
)
rep('.jno{font:11px "JetBrains Mono",var(--ff),monospace;color:var(--dim)}', "")
rep("#rSetup .mono,#v-results .jno{font-size:12px}", "#rSetup .mono{font-size:12px}")

# 검사 목록: 고른 줄의 초록 줄은 두고, 글자 시작 위치는 머리글 · 다른 줄과 맞춘다
rep(
    "#v-checks .tbl th{white-space:nowrap}",
    "#v-checks .tbl th{white-space:nowrap}#v-checks .tbl :is(th,td):first-child{padding-left:10px}",
)
# 칸 아래 작은 안내 글 (응답 대기 · 질문 개수)
rep(
    "\n#v-setup .submit{position:sticky",
    "\n.pbn{line-height:1.5;overflow-wrap:anywhere}.form .pbn.bad{color:var(--red)}.pbn:empty{display:none}\n#v-setup .submit{position:sticky",
)

# 질문 개수: 고르기 → 직접 적기. 비우면 전체, 파일보다 크면 전체로 돌리고 그렇다고 알려 준다. 0 · 글자는 시작을 막는다
rep(
    '<label>질문 개수<select id="sLim"></select></label>',
    '<label>질문 개수<input id="sLim" inputmode="numeric" autocomplete="off" aria-describedby="sLimH"><small class="pbn" id="sLimH" role="status"></small></label>',
)
rep(
    'limFill();qGhost();const q=$("sQ").value.trim(),n=$("sLim").value.trim();',
    'const L=limFill();qGhost();const q=$("sQ").value.trim(),n=L.n;',
)
rep("go.disabled=!api||!b||!q||RUNNING;", "go.disabled=!api||!b||!q||L.bad||RUNNING;")
rep(
    '!q?"질문 파일을 적어 주세요":""}',
    '!q?"질문 파일을 적어 주세요":L.bad?"질문 개수를 고쳐 주세요":""}',
)
rep('limit:$("sLim").value,', "limit:limFill().n,")
rep_re(
    r"/\* 질문 개수: 시험지보다 큰 값은.*?\{passive:false\}\);",
    """/* 질문 개수: 직접 적는다. n은 marker run에 넘길 값 ("" = 전체) */
function limFill(){const el=$("sLim"),h=$("sLimH"),q=$("sQ").value.trim(),s=(DATA.questionSets||[]).find(x=>x.path===q),max=s?s.n:PICKN[q],m=/^(\\d+)\\s*(?:개|문항)?$/.exec(el.value.trim()),k=m?+m[1]:0,bad=!!el.value.trim()&&k<1,all=!k||!!max&&k>=max;
 el.placeholder="전체"+(max?" ("+max+"문항)":"");h.classList.toggle("bad",bad);el.setAttribute("aria-invalid",String(bad));
 h.textContent=bad?"1 이상의 숫자로 적어 주세요. 비워 두면 전체를 물어요":!k?"비워 두면 전체를 물어요":max&&k>max?"이 파일에는 "+max+"문항만 있어서 전부 물어요":all?"전부 물어요":"앞에서부터 "+k+"문항만 물어요";
 return{n:bad||all?"":String(k),bad}}""",
)

# 응답 대기: 고르는 목록 (기본 240초). 고르면 봇 설정 파일의 timeout_sec에 적는다. 목록에 없는 값도 그대로 보인다
rep(
    '<label>응답 대기<input id="sWait" readonly></label>',
    '<label>응답 대기<select id="sWait" aria-describedby="sWaitH"></select><small class="pbn" id="sWaitH" role="status"></small></label>',
)
rep('$("sWait").value=b&&b.timeoutSec?b.timeoutSec+" s":"기본";', "waitFill(b);")
rep(
    "/* 봇 설명서: 저장 안 한 글은",
    """/* 응답 대기: 파일에 값이 없으면 기본(240초)을 보이고, 검사를 시작할 때 적는다. 예시 봇은 못 고쳐서 실제 값(없으면 120초)만 보인다 */
const WAITS=[30,60,120,240,600],WAIT0=240;let WAITB="";
function waitFill(b){const el=$("sWait"),v=b?b.timeoutSec||(b.example?120:WAIT0):WAIT0,key=b?b.full+"|"+v:"";if(el.options.length&&WAITB===key)return;WAITB=key;
 el.innerHTML=[...new Set([...WAITS,v])].sort((x,y)=>x-y).map(s=>`<option value="${s}">${s}초${s===WAIT0?" (기본)":""}</option>`).join("");el.value=String(v);el.disabled=!b||b.example;
 $("sWaitH").className="pbn";$("sWaitH").textContent=b&&b.example?"예시 봇은 고칠 수 없어요":"봇의 답을 이만큼 기다려요"}
async function waitSave(){const b=pfBot(),v=+$("sWait").value,h=$("sWaitH"),api=window.pywebview&&window.pywebview.api;if(!api||!b||b.example||b.timeoutSec===v)return true;
 const r=await api.save_timeout(b.full,v);if(r.ok){b.timeoutSec=v;if(pfBot()===b)WAITB=b.full+"|"+v}
 if(pfBot()===b){h.className=r.ok?"pbn":"pbn bad";h.textContent=r.ok?"봇 설정 파일에 저장했어요":r.error}return r.ok}
$("sWait").addEventListener("change",waitSave);
/* 봇 설명서: 저장 안 한 글은""",
)
rep(
    " const r=await api.start_check({bot:",
    ' if(!await waitSave()){M.className="smsg bad";M.textContent="응답 대기를 저장하지 못해서 시작하지 않았어요";return}\n const r=await api.start_check({bot:',
)

rep(
    '`<option value="${s}">${s}초${s===WAIT0?" (기본)":""}</option>`',
    '`<option value="${s}">${dur(s)}${s===WAIT0?" (240초, 기본)":""}</option>`',
)
# 결과 맨 위: 제목은 봇 이름, 한 줄에는 때 · 답 개수 · 걸린 시간만. 재현할 때 쓰는 값(폴더 · 파일 · 모델 · p- · g-)은 "자세히"에
rep(
    '<p id="rDone">–</p><p id="rSetup"></p></div>',
    '<p id="rDone">–</p><details id="rMore"><summary>자세히</summary><dl id="rSetup"></dl></details></div>',
)
rep(
    '$("rT").textContent="결과 · "+r.name;',
    '$("rT").textContent=r.bots.join(", ")||r.name;',
)
rep_re(
    r' \$\("rDone"\)\.textContent=`\$\{r\.file\}.*?`;\n',
    """ $("rDone").innerHTML=[r.modified,"답 "+s.n+"개",r.times&&"걸린 시간 "+dur(r.times.totalSeconds)].filter(Boolean).map(x=>`<span>${esc(x)}</span>`).join("")+(st.mixed?'<span class="bad">채점 설정이 섞임</span>':"");
""",
)
rep_re(
    r' \$\("rSetup"\)\.innerHTML=\[.*?\.join\(" · "\);\n',
    """ $("rSetup").innerHTML=[["검사 폴더",r.name],["결과 파일",r.file],["걸린 시간",r.times&&`봇 ${dur(r.times.botSeconds)} · 채점 ${dur(r.times.judgeSeconds)} · 그 밖 ${dur(r.times.otherSeconds)}`],["채점기",judgeName(r.markerVersion)],["모델",st.model],["effort",st.reasoning_effort],["프롬프트",st.prompt],["숫자 대조",st.grep]].filter(x=>x[1]).map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join("");
""",
)
rep("#v-results.none #rSetup{display:none}", "#v-results.none #rMore{display:none}")
rep(
    "#rSetup b{font-weight:500;color:var(--ink)}#rSetup .mono{font-size:12px}",
    "#v-results .ph1{align-items:flex-start}#rDone span+span{margin-left:22px}#rDone .bad{color:var(--red)}#rMore{margin-top:8px;font-size:12px}#rMore summary{cursor:pointer;color:var(--mute);width:max-content}#rMore summary:hover{color:var(--ink)}#rMore summary:focus-visible{outline:2px solid var(--lime);outline-offset:3px;border-radius:3px}"
    "#rSetup{margin:12px 0 2px;display:grid;gap:7px}#rSetup>div{display:grid;grid-template-columns:76px minmax(0,1fr);gap:12px}#rSetup dt{color:var(--dim)}#rSetup dd{margin:0;overflow-wrap:anywhere}",
)

# 시험지: 번호 칸은 그 시험지의 가장 긴 번호에 맞춰 넓힌다. 아주 긴 번호는 칸 안에서 줄을 바꾼다 (실시간도)
rep(
    "<tr><th>ID</th><th>질문</th>",
    '<tr><th style="width:${idW(vis)}px">ID</th><th>질문</th>',
)
rep(
    "const qid=i=>",
    'const idW=rs=>Math.min(190,Math.max(76,26+8.2*Math.max(0,...rs.map(r=>[...String(r.id)].reduce((n,c)=>n+(c>"\\u10ff"?1.7:1),0)))));\nconst qid=i=>',
)
rep(
    ".tbl tbody tr{cursor:default}.qtab td:first-child{white-space:nowrap}",
    ".tbl tbody tr{cursor:default}.fi .id{overflow-wrap:anywhere}",
)

# 비교의 질문마다 보기: 번호 줄 대신 왼쪽 질문 목록(나빠진 것부터), 오른쪽 이전 · 이후 답. 거르기 · 찾기 · 위아래 키. 5개든 1,000개든 같다
rep_re(
    r'<div class="phd" id="qgH".*?<div class="side2" id="qd"></div>',
    """<div class="phd" id="qgH" style="margin-top:34px"><h2>질문마다 보기</h2></div>
      <div class="qsp" id="qsp"><div class="ql"><div class="chips" id="qnF"></div><input id="qs" type="search" autocomplete="off" placeholder="질문이나 번호로 찾기" aria-label="질문이나 번호로 찾기">
        <div class="qll" id="qg" role="listbox" tabindex="0" aria-label="질문 목록"></div></div>
      <div class="side2" id="qd"></div></div>""",
)
rep(
    "번호를 누르면 이전 답과 이후 답이 나란히 나와요.",
    "질문을 누르면 이전 답과 이후 답이 나란히 나와요. 나빠진 질문이 맨 위에 있고, 위아래 화살표 키로도 넘겨요.",
)
rep_re(
    r"\.qgrid\{grid-template-columns:repeat\(auto-fill.*?\.qgrid button:focus-visible\{[^}]*\}",
    """.qsp{display:grid;grid-template-columns:320px minmax(0,1fr);gap:18px;align-items:start;margin-top:14px}.qsp.no{grid-template-columns:minmax(0,1fr)}.qsp.no>.ql{display:none}.qsp .side2{margin-top:0}
.ql{display:grid;gap:10px;min-width:0;position:sticky;top:12px}.ql .chip:disabled{opacity:.45;cursor:not-allowed}.ql input{box-sizing:border-box;width:100%;height:36px;padding:0 14px;background:var(--bg2);border:1px solid var(--hair);color:var(--ink);font:13.5px var(--ff)}.ql input:focus-visible{outline:2px solid var(--lime);outline-offset:1px}
.qll{max-height:min(520px,calc(100vh - 220px));min-height:44px;overflow-y:auto;border:1px solid var(--hair);border-radius:6px}.qll:focus-visible{outline:2px solid var(--lime);outline-offset:1px}.qll>p{margin:0;padding:14px;font-size:13px;color:var(--mute)}
.rbar{position:absolute;left:0;top:0;width:2px;background:var(--good);pointer-events:none;transition:transform .18s ease-out,height .18s ease-out}.qll{position:relative}@media(prefers-reduced-motion:reduce){.rbar{transition:none}}
.qi{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:10px;align-items:center;height:38px;padding:0 12px;cursor:pointer;font-size:13px;color:var(--mute);content-visibility:auto;contain-intrinsic-height:38px}.qi+.qi{border-top:1px solid var(--hair)}.qi:hover{color:var(--ink)}.qi[aria-selected=true]{background:var(--bg2);color:var(--ink)}
.qi>span:first-child{font:12px "JetBrains Mono",var(--ff),monospace;min-width:var(--qw,2ch);text-align:right}.qi>span:nth-child(2){overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.qi em{font-style:normal;font-size:12px;white-space:nowrap}.qi em:is(.b,.w){color:var(--ink);padding:0 2px;background:linear-gradient(transparent 70%,var(--mkr) 70%)}.qi em.b{background:linear-gradient(transparent 70%,var(--mkg) 70%)}.qi em.sb{color:var(--red)}
@media(max-width:1000px){.qsp{grid-template-columns:minmax(0,1fr)}.ql{position:static}.qll{max-height:240px}}""",
)
rep("let CQ=0;", 'let CQ=0,CF="all",CK=[],CP=[],CV=[];')
rep(
    "if(runs.length<2){const o=t=>`<option>${esc(t)}</option>`;",
    'if(runs.length<2){$("qgH").hidden=true;$("qsp").classList.add("no");CK=[];const o=t=>`<option>${esc(t)}</option>`;',
)
rep(
    ' $("qgH").hidden=!same;\n if(!same){',
    ' $("qgH").hidden=!same;$("qsp").classList.toggle("no",!same);\n if(!same){CK=[];',
)
rep_re(
    r" if\(CQ>=same\)CQ=0;\n.*?(?=\$\(\"qd\"\)\.addEventListener\(\"click\")",
    """ CP=pairs.map(([x,y],i)=>({i,x,y,g:cmpKind(x,y),t:String(y.question||x.question||y.id)})).sort((p,q)=>CG.indexOf(p.g[0])-CG.indexOf(q.g[0])||p.i-q.i);
 if(CK[0]!==a||CK[1]!==b){CK=[a,b];CF="all";$("qs").value="";CQ=CP[0].i}qlDraw()}
/* 질문 목록 차례: 나빠짐 → 그대로 오답 → 좋아짐 → 그대로 부분 · 판정 실패 → 그대로 정답 */
const CG=["w","sb","b","","g"];
function cmpKind(x,y){const d=rank(y.verdict)-rank(x.verdict);return d<0?["w","나빠짐"]:d>0?["b","좋아짐"]:BAD.has(y.verdict)?["sb","그대로 오답"]:GOOD.has(y.verdict)?["g","그대로 정답"]:["",y.verdict==="partial"?"그대로 부분":"판정 실패"]}
const QB=document.createElement("i");QB.className="rbar";QB.setAttribute("aria-hidden","true");
const barTo=(b,e)=>{b.hidden=!e;if(e){b.style.height=e.offsetHeight+"px";b.style.transform=`translateY(${e.offsetTop}px)`}};
function qlDraw(){const s=$("qs").value.trim().toLowerCase(),n=k=>CP.filter(p=>k==="all"||p.g[0]===k).length;
 $("qnF").innerHTML=[["all","전체"],["w","나빠짐"],["b","좋아짐"],["sb","그대로 오답"]].map(([k,l])=>`<button class="chip" type="button" data-k="${k}" aria-pressed="${CF===k}" ${n(k)?"":"disabled"}>${l}<em>${n(k)}</em></button>`).join("");
 CV=CP.filter(p=>(CF==="all"||p.g[0]===CF)&&(!s||String(p.i+1)===s||String(p.y.id).toLowerCase().includes(s)||p.t.toLowerCase().includes(s)));
 const at=CV.findIndex(p=>String(p.i+1)===s);if(at>0)CV.unshift(...CV.splice(at,1));
 if(CV.length&&(at>=0||!CV.some(p=>p.i===CQ)))CQ=CV[0].i;
 $("qg").style.setProperty("--qw",String(CP.length).length+"ch");
 $("qg").innerHTML=CV.map(p=>`<div class="qi" role="option" id="qi${p.i}" data-i="${p.i}" title="${esc(String(p.y.id))}"><span>${p.i+1}</span><span>${esc(p.t)}</span><em class="${p.g[0]}">${p.g[1]}</em></div>`).join("")||"<p>맞는 질문이 없어요</p>";$("qg").append(QB);qlSel()}
function qlSel(){const L=$("qg"),o=L.querySelector("[aria-selected=true]"),e=CV.length?$("qi"+CQ):null;if(o)o.removeAttribute("aria-selected");if(!e){L.removeAttribute("aria-activedescendant");$("qd").hidden=true;barTo(QB,null);return}
 e.setAttribute("aria-selected","true");barTo(QB,e);L.setAttribute("aria-activedescendant",e.id);const r=e.getBoundingClientRect(),b=L.getBoundingClientRect();if(r.top<b.top||r.bottom>b.bottom)e.scrollIntoView({block:"nearest"});
 const {x,y}=CP.find(p=>p.i===CQ),a=DATA.runs[+$("cA").value],z=DATA.runs[+$("cB").value];$("qd").hidden=false;
 $("qd").innerHTML=`<div><div class="lb"><span>${esc(String(y.id))} · 이전 · ${esc(a.name)}</span>${ctag(x.verdict)}</div><p>${esc(x.question||"")}</p><p>${esc(x.answer||"(답 없음)")}</p><p class="why">${esc(x.reason||"")}</p></div><div><div class="lb"><span>이후 · ${esc(z.name)}</span>${ctag(y.verdict)}</div><p>${esc(y.question||"")}</p><p>${esc(y.answer||"(답 없음)")}</p><p class="why">${esc(y.reason||"")}</p></div>`}
""",
)
rep_re(
    r"\$\(\"qg\"\)\.addEventListener\(\"click\"[^\n]*",
    """$("qg").addEventListener("click",e=>{const b=e.target.closest(".qi");if(!b)return;CQ=+b.dataset.i;qlSel()});
$("qnF").addEventListener("click",e=>{const b=e.target.closest("button");if(!b||b.disabled)return;CF=b.dataset.k;qlDraw();$("qnF").querySelector("[aria-pressed=true]").focus()});
$("qs").addEventListener("input",qlDraw);
const qlKey=e=>{const at=CV.findIndex(p=>p.i===CQ),d={ArrowDown:1,ArrowUp:-1,PageDown:10,PageUp:-10}[e.key],n=d?at+d:e.key==="Home"&&e.target.id==="qg"?0:e.key==="End"&&e.target.id==="qg"?CV.length-1:null;
 if(n==null||!CV.length||e.isComposing)return;e.preventDefault();CQ=CV[Math.max(0,Math.min(n,CV.length-1))].i;qlSel()};
$("qg").addEventListener("keydown",qlKey);$("qs").addEventListener("keydown",qlKey);""",
)
# 검사 목록: 줄 어디를 눌러도 결과가 열린다. 이름을 끌어서 복사하는 중이면 열지 않는다
rep(
    'if(!e.target.closest(".go"))return;const tr=e.target.closest("tr[data-k]");loadRun(+tr.dataset.k);runsTable();location.hash="results";route()',
    'const tr=e.target.closest("tr[data-k]");if(!tr||!e.target.closest(".go")&&String(getSelection()))return;clearTimeout(RGO);const k=+tr.dataset.k,go=()=>{loadRun(k);runsTable();location.hash="results";route()};barTo($("runBar"),tr);if(k===RUN||rm)return go();RGO=setTimeout(go,190)',
)
rep(
    '$("runs").addEventListener("click"',
    '/* 초록 막대: 누른 줄로 옮겨 간 다음 결과를 연다 */\nlet RGO=0;const runBar=()=>barTo($("runBar"),document.querySelector("#runs tr.cur"));addEventListener("resize",runBar);\n$("runs").addEventListener("click"',
)
rep(
    ' if(key==="results")results();',
    ' if(key==="checks")runBar();if(key==="results")results();',
)
rep(
    '<table class="tbl"><thead><tr><th>검사</th>',
    '<div class="rel"><i class="rbar" id="runBar" aria-hidden="true"></i><table class="tbl"><thead><tr><th>검사</th>',
)
rep('<tbody id="runs"></tbody></table>', '<tbody id="runs"></tbody></table></div>')
rep(
    ".tbl tr.cur td:first-child{box-shadow:inset 2px 0 0 var(--good);padding-left:10px}",
    ".rel{position:relative}",
)
# 재현율 · 정밀도: 풀어 쓴 말 없이 이름만. 뜻은 마우스를 올리면 나온다
rep(
    "<span>최근 검사 · 놓치지 않은 비율 (재현율)</span>",
    '<span title="가장 최근 검사에서, 사람이 틀렸다고 한 답 중 MARKER도 잡은 비율">재현율</span>',
)
rep(
    "<span>최근 검사 · 괜히 잡지 않은 비율 (정밀도)</span>",
    '<span title="가장 최근 검사에서, MARKER가 틀렸다고 한 답 중 진짜 틀린 비율">정밀도</span>',
)
rep(
    ".tbl tbody tr{cursor:default}",
    ".tbl tbody tr{cursor:default}#runs tr[data-k]{cursor:pointer}#runs tr[data-k]:hover .go{color:var(--ink);border-bottom-color:var(--ink)}",
)
rep(
    "<span>놓치지 않았나요? 사람이 틀렸다고 한 답 중 MARKER도 잡은 비율 (재현율 · ${esc(L.recall_of)})</span>",
    '<span title="사람이 틀렸다고 한 답 중 MARKER도 잡은 비율">재현율 · ${esc(L.recall_of)}</span>',
)
rep(
    "<span>괜히 잡지 않았나요? MARKER가 틀렸다고 한 답 중 진짜 틀린 비율 (정밀도 · ${esc(L.precision_of)})</span>",
    '<span title="MARKER가 틀렸다고 한 답 중 진짜 틀린 비율">정밀도 · ${esc(L.precision_of)}</span>',
)
rep(".ql .chip:disabled{", ".ql .chip{padding:4px 8px}.ql .chip:disabled{")
# 메뉴: 접히면 로고만 남고, 마우스를 올리거나 키보드로 가면 펴기 버튼으로 바뀐다. 좁은 창에서 펴면 본문 위에 겹쳐 뜨고, 고르면 접힌다
rep_re(
    r' const set=m=>\{B\.classList\.toggle\("folded",m\);[^\n]*',
    """ /* own: 넓은 창에서 사람이 접어 둔 상태(저장함). over: 좁은 창에서 잠깐 펴 둔 상태 */
 const N=matchMedia("(max-width:1000px)");let own=false,over=false;
 const show=()=>{const m=N.matches?!over:own,l=m?"메뉴 펴기":"메뉴 접기";B.classList.toggle("folded",m);B.classList.toggle("over",N.matches&&over);F.setAttribute("aria-expanded",String(!m));F.setAttribute("aria-label",l);F.title=m?"":l+" (Ctrl+B)"};
 const set=m=>{if(N.matches)over=!m;else{own=m;try{localStorage.setItem("marker.mini",m?"1":"")}catch(e){}}show()},shut=()=>{if(over){over=false;show()}};
 N.addEventListener("change",()=>{over=false;show()});document.querySelector(".menu").addEventListener("click",e=>{if(e.target.closest("a"))shut()});B.addEventListener("click",e=>{if(e.target===B)shut()});
 addEventListener("keydown",e=>{if(e.key==="Escape"&&over&&$("opt").hidden){shut();F.focus()}});""",
)
rep_re(
    r'let m0="";try\{m0=localStorage\.getItem\("marker\.mini"\)\|\|""\}catch\(e\)\{\}set\(!!m0\);',
    'try{own=!!localStorage.getItem("marker.mini")}catch(e){}show();',
)
rep_re(
    r"@media\(max-width:1000px\)\{\.body\{grid-template-columns:64px minmax\(0,1fr\)\}.*?justify-items:center\}",
    "@media(max-width:1000px){",
)
rep(
    ".folded .fold{margin:0}",
    """.folded .fold{margin:0;position:relative}
.folded .fold::before{content:"";width:12px;height:12px;background:var(--lime)}.folded .fold svg,.folded .fold:is(:hover,:focus-visible)::before{display:none}.folded .fold:is(:hover,:focus-visible) svg{display:block}
.folded .fold::after{content:attr(aria-label) "  Ctrl+B";white-space:pre;position:absolute;left:calc(100% + 12px);top:50%;transform:translateY(-50%);z-index:60;padding:5px 9px;border-radius:6px;background:var(--ink);color:var(--bg);font:500 12px/1.4 var(--ff);pointer-events:none;display:none}.folded .fold:is(:hover,:focus-visible)::after{display:block}
@media(max-width:1000px){.body,.body.folded{grid-template-columns:56px minmax(0,1fr);position:relative}.body>.main{grid-column:2}.body.over .side{position:absolute;inset:0 auto 0 0;width:236px;box-sizing:border-box;z-index:50;box-shadow:0 0 24px rgba(0,0,0,.25);animation:sideIn .15s ease-out}.body.over::after{content:"";position:absolute;inset:0;z-index:40;background:rgba(0,0,0,.28)}}
@keyframes sideIn{from{transform:translateX(-24px);opacity:.4}}@media(prefers-reduced-motion:reduce){.body.over .side{animation:none}}""",
)
# 새 검사: 제목 크기를 하나로, 위쪽 선은 하나만, 봇 파일 이름은 한 줄을 다 쓰고, 시작 버튼이 흐리면 이유를 옆에 보인다
rep('<label>봇 파일<select id="sBot">', '<label class="wide">봇 파일<select id="sBot">')
rep(
    '</div><button class="btn" type="submit" id="sGo" disabled>검사 시작하고 실시간 보기 →</button></div>',
    '</div><div class="goB"><small id="sWhy" role="status"></small><button class="btn" type="submit" id="sGo" aria-describedby="sWhy" disabled>검사 시작하고 실시간 보기 →</button></div></div>',
)
rep(
    "#v-setup{padding-bottom:16px}",
    "#v-setup{padding-bottom:16px}#v-setup .ph1{border-bottom:0;padding-bottom:0}.form legend{padding:0;align-items:baseline;gap:12px}.form legend>span:first-child,.pfh b{font-size:15px;font-weight:700;color:var(--ink)}.form legend .mono{overflow-wrap:anywhere}.goB{display:flex;align-items:center;justify-content:flex-end;gap:8px 14px;flex-wrap:wrap;flex:none;max-width:60%}.goB small{font-size:13px;color:var(--ink)}.goB small:empty{display:none}",
)
rep(
    ' go.title=!api?"marker ui 창에서만 돌아요":RUNNING?"검사가 돌고 있어요":!q?"질문 파일을 적어 주세요":L.bad?"질문 개수를 고쳐 주세요":""}',
    ' $("sBot").title=b?$("sBot").selectedOptions[0].textContent:"";\n $("sWhy").textContent=RUNNING?"":!api?"marker ui 창에서만 시작할 수 있어요":!b?"봇 설정 파일이 없어요":!q?"질문 파일을 골라 주세요":L.bad?"질문 개수를 고쳐 주세요":""}',
)

# 비교: 버튼 크기를 다른 화면과 맞춘다. 설명 물음표는 제목 옆으로, 저장은 결과의 내보내기와 같은 버튼으로
rep(
    '<div class="ph1"><div><h1>비교</h1></div>',
    '<div class="ph1"><div class="cmpT"><h1>비교</h1><!--tq--></div>',
)
rep(
    '<button class="btn" type="button" id="cSave"',
    '<button class="tbtn" type="button" id="cSave"',
)
_tq = re.search(
    r'      <div class="tqr">(<span class="tq">.*?</span></span></span>)</div>\n',
    t,
    re.S,
)
rep(_tq[0], "")
rep("<!--tq-->", _tq[1])
rep(
    ".tqr{position:relative;z-index:30;height:0}.tq{position:absolute;right:0;top:8px}",
    "#v-compare .ph1{align-items:center}.cmpT{display:flex;align-items:center;gap:10px}.tq{position:relative;z-index:30}",
)
rep(
    ".tq>.tip{position:absolute;top:100%;right:0;",
    ".tq>.tip{position:absolute;top:100%;left:0;",
)
rep("gap:16px;align-items:end;max-width:860px}", "gap:16px;align-items:end}")
rep(
    ".pick select{width:100%;height:38px;",
    ".pick select{width:100%;height:36px;font:13.5px var(--ff);",
)
rep("font-size:16px;line-height:38px;", "font-size:16px;line-height:36px;")
rep(
    ".cmpT{display:flex",
    "#cSave{box-sizing:border-box;height:36px;padding:0 14px;display:inline-flex;align-items:center;font-size:13.5px}#cSave:disabled{opacity:.45;cursor:not-allowed}.cmpT{display:flex",
)

# 내보내기 · 저장: 글자 없는 작은 아이콘 버튼. 이름은 마우스를 올리거나 키보드로 가면 아래에 뜬다
_up = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><path d="m16 6-4-4-4 4"/><path d="M12 2v13"/></svg>'
rep(
    '<button class="tbtn" type="button" disabled title="아직 연결 안 됨">파일로 내보내기 (준비 중)</button>',
    '<button class="icb" type="button" aria-disabled="true" aria-label="파일로 내보내기 · 준비 중">'
    + _up
    + "</button>",
)
rep_re(
    r'<button class="tbtn" type="button" id="cSave"([^>]*)>파일로 저장</button>',
    '<button class="icb" type="button" id="cSave" aria-label="파일로 저장" disabled aria-describedby="tSave">'
    + _up
    + "</button>",
)
rep_re(
    r"#cSave\{box-sizing[^}]*\}#cSave:disabled\{[^}]*\}",
    ".icb{all:unset;box-sizing:border-box;position:relative;width:36px;height:36px;display:grid;place-items:center;border-radius:6px;color:var(--ink);cursor:pointer}.icb:hover{background:color-mix(in srgb,var(--ink) 8%,transparent)}.icb:focus-visible{outline:2px solid var(--lime);outline-offset:1px}.icb:is(:disabled,[aria-disabled=true]){cursor:not-allowed}.icb:is(:disabled,[aria-disabled=true]) svg{opacity:.45}.icb::after{content:attr(aria-label);white-space:nowrap;position:absolute;right:0;top:calc(100% + 6px);z-index:60;padding:5px 9px;border-radius:6px;background:var(--ink);color:var(--bg);font:500 12px/1.4 var(--ff);pointer-events:none;display:none}.icb:is(:hover,:focus-visible)::after{display:block}#v-checks .tbl td:nth-child(3){white-space:nowrap}",
)

# 위치: 어느 화면이든 제목 · 설명 · 첫 구분선 · 본문이 같은 자리에서 시작하고, 오른쪽 버튼은 제목 줄 가운데에 온다
rep(
    "#v-results .ph1{padding:18px 0 14px}#v-results .ph1 p{font-size:13.5px;margin-top:6px}#v-results .ph1{align-items:flex-start}",
    "#v-results .ph1{padding-bottom:14px}",
)
rep("#v-compare .ph1{align-items:center}", "")
rep("#v-results .grid2{margin-top:16px}", "#v-results .grid2{margin-top:18px}")
rep(
    "\n</style>",
    """
/* 위치 맞추기 */
.ph1{align-items:flex-start;flex-wrap:nowrap}.ph1>div:first-child{flex:1;min-width:0}.ph1 .acts{flex:none;align-self:flex-end;margin-bottom:-10px}#v-results .ph1 .acts{margin-bottom:-4px}#cSave{margin-right:-9px}
.form{margin-top:21px}.nums:not(.six){grid-template-columns:repeat(5,minmax(0,1fr))}.nums:not(.six)>div{padding-top:18px;padding-bottom:16px}.qsgrid{margin-top:4px}
/* 목록의 첫 글자는 모두 왼쪽 선에서 10px */
.qtab :is(th,td):first-child{padding-left:10px}.dlist button{padding-inline:10px}.dlist li.m{padding-inline:10px}
/* 두 칸은 상자 테두리가 아니라 글자 첫 줄을 맞춘다 */
.qtab td,.qtab td.exp{vertical-align:baseline}.qtab td:last-child{vertical-align:middle}
@container(min-width:1080px){#v-questions .qsets{margin-top:12px}}
.qsp .side2{grid-template-rows:auto auto auto 1fr}.qsp .side2>div:not(.cmpE){display:grid;grid-row:1/-1;grid-template-rows:subgrid}
/* 비교: 점수는 한 줄로 줄이고, 질문마다 보기가 창 아래 끝까지 채운다. 목록과 답은 각자 안에서 스크롤된다 */
#v-compare:not([hidden]){display:flex;flex-direction:column;min-height:100%;box-sizing:border-box;padding-bottom:18px}#v-compare>*{flex:none}
.cmpN{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 28px;margin:14px 0 0;padding:10px 0;border:solid var(--hair);border-width:1px 0;list-style:none;font-size:12px;color:var(--mute)}.cmpN:empty{display:none}.cmpN li{display:flex;align-items:baseline;gap:7px;white-space:nowrap}.cmpN b{font-size:15px;font-weight:500;color:var(--ink)}.cmpN li:first-child{font-size:13.5px}.cmpN li:first-child b{font-size:21px;letter-spacing:-.02em}.cmpN .up{color:var(--good)}.cmpN .dn{color:var(--red)}
#qgH{margin:20px 0 0}#qgH h2{margin:0;font-size:15px;line-height:1.4}
#v-compare>.qsp:not(.no){flex:1 0 240px;min-height:0;margin-top:8px;align-items:stretch;grid-template-rows:minmax(0,1fr)}.qsp .side2{overflow:auto}
.qsp .ql{position:static;margin-top:9px;display:flex;flex-direction:column}.qsp .ql>*{flex:none}.qsp .ql>.qll{flex:1 1 0;max-height:none}
@media(max-width:1000px){.qsp:not(.no){grid-template-columns:250px minmax(0,1fr)}.qsp .side2{grid-template:none/minmax(0,1fr);align-content:start}.qsp .side2>div:not(.cmpE){display:block;grid-row:auto}.qsp .side2>div+div{border-left:0;border-top:1px solid var(--hair)}}
</style>""",
)
rep("${idW(vis)}px", "${idW(vis)+6}px")
rep_re(r"\.delta\{width.*?\.delta td\.r,\.delta th\.r\{[^}]*\}\n", "")
rep(
    '<table class="delta" id="dt"></table>',
    '<ul class="cmpN" id="dt" aria-label="점수 비교: 이전, 이후, 변화"></ul>',
)
rep(' id="qgH" style="margin-top:34px"', ' id="qgH"')
rep_re(
    r'\(sameQ\?"":`<span>겹치는 질문 \$\{same\}개만 비교해요</span>`\)',
    "`<span>${sameQ?`질문 ${same}개`:`겹치는 질문 ${same}개만 비교해요`}</span>`",
)
rep_re(
    r'\$\("dt"\)\.innerHTML=`<thead>.*?</tbody>`;',
    """$("dt").innerHTML=rows.filter((r,i)=>!i||r[1]||r[2]).map(([l,x,y,dir,u])=>{const d=y-x;return`<li>${l} <b>${x}${u} → ${y}${u}</b> <span class="${d*dir>0?"up":d?"dn":""}">${d>0?"+":""}${d?d+(u&&"%p"):"그대로"}</span></li>`}).join("");""",
)
rep(
    '$("qd").innerHTML=`<div><div class="lb">',
    '$("qd").scrollTop=0;$("qd").innerHTML=`<div><div class="lb">',
)

# 문서: 고른 검사에 쓰인 문서부터, 문제 있는 문서가 위로. 결과의 "정답 쪽"에서 바로 열리고, PDF를 화면에서 넣는다
rep(
    '<div class="ph1"><div><h1 id="dcT"></h1><p id="dcP"></p></div></div><p class="dcmsg" id="dcNone" hidden>문서가 없어요. 이 폴더의 data/ 아래에 PDF를 넣고 창을 다시 열어 주세요.</p>',
    '<div class="ph1"><div><h1 id="dcT"></h1><p id="dcP"></p></div><div class="acts"><button class="btn" type="button" id="dcAdd">문서 추가</button></div></div><p class="dcadd" id="dcAddM" role="status"></p><div class="dcv" id="dcV"><div class="chips" id="dcView"></div><label id="dcRunL">검사 <select id="dcRun"></select></label></div><p class="dcmsg" id="dcNone" hidden>아직 문서가 없어요. 오른쪽 위 "문서 추가"로 PDF를 넣어 주세요.</p>',
)
rep(
    '<p class="m" id="dcMore"></p>',
    '<p class="m" id="dcMore"></p><p class="m" id="dcNo"></p>',
)
rep(
    "</style>",
    """.dcv{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center;margin-top:18px}#dcRunL{display:flex;align-items:center;gap:8px;font-size:12.5px;color:var(--mute);min-width:0}#dcRun{max-width:340px;height:30px;padding:0 8px;background:var(--bg2);border:1px solid var(--hair);color:var(--ink);font:13px var(--ff)}
.dcadd{margin:12px 0 0;font-size:13.5px}.dcadd:empty{display:none}.dcadd .bad{color:var(--red)}#dcAdd:disabled{opacity:.45;cursor:not-allowed}#dcNo{margin:4px 0 0}#dcMini{margin-top:14px}#dcNo:empty,#dcMore:empty{display:none}
#dcList.long{max-height:60vh;overflow:auto}#v-docs .dnew{margin-left:8px;font-size:11.5px;color:var(--good)}#v-docs .dlist .ocr{margin-left:0}.dcwho{margin:0 0 14px;padding:10px 12px;border:1px solid var(--hair);border-radius:6px;font-size:13.5px;line-height:1.5}
</style>""",
)
rep(
    r"""where=[it.goldSource,(it.goldPages||[]).length?it.goldPages.join(", ")+"쪽":""].filter(Boolean).join(" · "),src=it.sources||[];""",
    r"""gp=it.goldPages||[],gb=(n,t)=>`<button type="button" class="go gp"${n==null?"":` data-g="${esc(n)}"`} aria-label="${esc(t)} · 문서 화면에서 열기">${esc(t)}</button>`,where=it.goldSource?esc(it.goldSource)+" · "+(gp.length?gp.map(n=>gb(n,n+"쪽")).join(" "):gb(null,"문서 열기")):(gp.length?esc(gp.join(", "))+"쪽 · ":"")+(it.type==="trap"?"":"시험지에 근거 문서 이름이 없어요."),src=it.sources||[];""",
)
rep(
    '<span class="fl">정답 쪽</span>${esc(where)}</p>',
    '<span class="fl">정답 쪽</span>${where}</p>',
)
rep(
    '$(p.rows).addEventListener("click",e=>{const el=e.target.closest(".ri");',
    '$(p.rows).addEventListener("click",e=>{const g=e.target.closest(".gp");if(g){window.openDoc(IT[+g.closest(".ri").dataset.i].goldSource,g.dataset.g?+g.dataset.g:null);return}const el=e.target.closest(".ri");',
)
rep_re(
    r' /\* 문서: DATA\.documents = data/ 아래 PDF 이름.*? \$\("dcq"\)\.addEventListener\("input",e=>\{dq=e\.target\.value;drawDocs\(\)\}\);\}\n',
    r""" /* 문서: DATA.documents = data/ 아래 PDF 이름. 쪽 글은 창이 read_document로, 지금 보이는 문서만 하나씩 읽는다 */
 const DOCS=()=>(DATA&&DATA.documents)||[],DR={},DSHOW=20,DNEW=new Set();let dsel=null,dpick=false,dpg=null,dwant=null,dmiss="",dq="",dname="",dbusy=false,dview="run",drun=null;
 const DN=new Map(),dnorm=s=>{s=String(s||"");let v=DN.get(s);if(v===undefined){v=s.normalize("NFC").split(/[\\/]/).pop().replace(/\.pdf$/i,"").replace(/\s+/g," ").trim().toLowerCase();DN.set(s,v)}return v};
 const dhit=(d,src)=>{const a=dnorm(d.name),b=dnorm(src);return!!b&&(a===b||a.startsWith(b+" "))};
 /* 이 문서를 근거로 쓴 질문. k를 주면 그 검사만, 없으면 최근 결과 먼저 · 아직 안 돌린 시험지는 그다음. 같은 질문은 한 번만 */
 function duse(d,k){const out=[],seen=new Set(),add=(id,q,o)=>{const x=id+"\n"+q;if(seen.has(x))return;seen.add(x);out.push({id,q,...o})};
  DATA.runs.forEach((r,n)=>(k==null||k===n)&&r.items.forEach((it,i)=>{const own=dhit(d,it.goldSource),gold=own?(it.goldPages||[]).map(Number):[],bot=(it.sources||[]).filter(s=>dhit(d,s.source)).map(s=>Number(s.page));
   if(own||bot.length)add(String(it.id),it.question||"",{own,gold,bot,run:n,i,verdict:it.verdict,name:r.name})}));
  if(k==null)QS().forEach((s,n)=>s.rows.forEach(r=>{if(dhit(d,r.source))add(r.id,r.text||"",{own:true,gold:(r.pages||[]).map(Number),bot:[],set:n,name:s.name})}));return out}
 /* 문서마다 근거 질문 수. 결과나 시험지가 바뀔 때만 다시 센다 (문서가 수천 개라 그릴 때마다 세면 멈춘다) */
 let UC={};const dcount=()=>{const r=DATA.runs,q=DATA.questionSets,l=DATA.documents;if(UC.r===r&&UC.n===r.length&&UC.q===q&&UC.l===l)return UC.m;
  const src=new Set();r.forEach(x=>x.items.forEach(it=>{src.add(it.goldSource);(it.sources||[]).forEach(s=>src.add(s.source))}));QS().forEach(s=>s.rows.forEach(x=>src.add(x.source)));
  const list=[...src],m=new Map(DOCS().map(d=>[d.path,list.some(s=>dhit(d,s))?duse(d).length:0]));UC={r,n:r.length,q,l,m};return m};
 /* 고른 검사에 쓰인 문서: 정답 근거 + 봇이 참고한 문서. PC에 없는 것도 이름으로 넣고, 방금 추가한 것은 늘 보인다 */
 let RC={};const inRun=()=>dview==="run"&&DATA.runs.length>0,rdocs=()=>{const r=DATA.runs[RUN],l=DATA.documents;if(RC.r===r&&RC.l===l&&RC.n===DNEW.size)return RC;
  const src=new Set();let none=0;r.items.forEach(it=>{if(it.goldSource)src.add(it.goldSource);else if(it.type!=="trap")none++;(it.sources||[]).forEach(s=>s.source&&src.add(s.source))});
  const S=[...src].sort((a,b)=>b.length-a.length),list=DOCS().filter(d=>DNEW.has(d.path)||S.some(s=>dhit(d,s)));
  S.forEach(s=>{if(!list.some(d=>dhit(d,s)))list.push({name:String(s).split(/[\\/]/).pop().replace(/\.pdf$/i,""),path:"?"+s,miss:true})});
  RC={r,l,n:DNEW.size,none,list:list.map(d=>({d,use:duse(d,RUN)}))};return RC};
 const hard=d=>{const r=DR[d.path];return r&&r.pages?r.pages.filter(p=>p.ocr):[]},pic=p=>p.why.length===1&&p.why[0]==="그림이 많은 쪽",on=(use,p)=>use.filter(x=>x.gold.includes(p)||x.bot.includes(p));
 /* 문제 있는 문서가 위로: 방금 추가 → PC에 없거나 못 연 문서 → 못 읽는 쪽에 질문이 걸린 문서 → 못 읽는 쪽이 있는 문서 */
 const drank=x=>{const h=hard(x.d);x.bad=h.filter(p=>!pic(p)).length;x.pic=h.length-x.bad;x.rel=x.use.filter(q=>h.some(p=>q.gold.includes(p.page)||q.bot.includes(p.page))).length;x.u=x.use.length;
  x.k=DNEW.has(x.d.path)?5:x.d.miss?(x.use.some(q=>q.own)?4:1):(DR[x.d.path]||{}).error?4:x.rel?3:h.length?2:0;return x};
 const dvis=()=>{const q=dnorm(dname),ok=d=>!q||dnorm(d.name).includes(q);let l;if(inRun())l=rdocs().list.filter(x=>ok(x.d)).map(x=>({...x}));
  else{const c=dcount();l=DOCS().filter(ok).map(d=>({d,u:DNEW.has(d.path)?1e9:c.get(d.path)||0})).sort((a,b)=>b.u-a.u).slice(0,DSHOW).map(({d})=>({d,use:duse(d)}))}
  return l.map(drank).sort((a,b)=>b.k-a.k||b.rel-a.rel||b.bad-a.bad||b.u-a.u)};
 $("dcT").textContent="문서";$("dcP").textContent="정답의 근거가 되는 문서를 제대로 읽을 수 있는지 봐요. 못 읽는 쪽에서 나온 질문은 봇이 틀려도 문서 탓일 수 있어요.";
 $("dcq").placeholder="이 문서에서 글자 찾기";$("dcq").setAttribute("aria-label","이 문서에서 글자 찾기");$("dcn").addEventListener("input",e=>{dname=e.target.value;drawDocs()});
 const plist=a=>a.slice(0,5).map(p=>p.page).join(", ")+"쪽"+(a.length>5?" 외 "+(a.length-5)+"쪽":"");
 const dst=x=>{const r=DR[x.d.path];if(x.d.miss)return'<span class="st fail">이 PC에 없어요</span>';if(!r)return'<span class="st">읽기 전</span>';if(r.error)return`<span class="st fail">읽기 실패</span> <span class="m">${esc(r.error)}</span>`;
  const h=hard(x.d),t=[];if(x.bad)t.push(x.bad===r.pages.length?"모든 쪽을 못 읽어요":`못 읽는 쪽 ${x.bad}개`);if(x.pic)t.push(`그림이 많은 쪽 ${x.pic}개`);
  return h.length?`<span class="ocr" title="${esc(plist(h))}">${t.join(" · ")}</span> <span class="m">관련 질문 ${x.rel}개</span>`:'<span class="st okk">모두 읽었어요</span>'};
 async function dload(){const api=window.pywebview&&window.pywebview.api;if(dbusy||!api)return;dbusy=true;
  try{for(;;){if($("v-docs").hidden)break;const sel=DOCS().find(d=>d.path===dsel),n=sel&&!DR[dsel]?sel:(dvis().find(x=>!x.d.miss&&!DR[x.d.path])||{}).d;if(!n)break;
   try{DR[n.path]=await api.read_document(n.path)}catch(e){DR[n.path]={error:"읽지 못했어요"}}drawDocs(true)}}finally{dbusy=false}}
 window.addEventListener("pywebviewready",()=>{$("dcAdd").disabled=false;if(!$("v-docs").hidden)drawDocs()});$("dcAdd").disabled=!window.pywebview;
 const wrong=v=>v!=null&&["bad","part"].includes(bucket(v));
 const uses=(us,p)=>us.length?`<div class="dcuse">${us.map(x=>`<div><p><span class="mono">${esc(x.id)}</span> ${esc(x.q)}</p><div>${x.run!=null?ctag(x.verdict):'<span class="m">아직 안 돌림</span>'}<span class="m">${(p==null?x.own:x.gold.includes(p))?"정답 근거"+(p==null&&x.gold.length?" "+x.gold.join(", ")+"쪽":""):"봇이 참고한 쪽"} · ${esc(x.name)}</span><button type="button" class="go" ${x.run!=null?`data-r="${x.run}" data-i="${x.i}">결과에서 보기`:`data-s="${x.set}">시험지에서 보기`} →</button></div></div>`).join("")}</div>`:'<p class="m">없어요.</p>';
 /* 바뀐 칸만 다시 그린다: 문서를 읽는 동안에도 골라 둔 글자가 풀리지 않게 */
 const put=(id,h)=>{const e=$(id);if(e.__h!==h){e.innerHTML=h;e.__h=h}};
 window.drawDocs=again=>{const all=DOCS(),runs=DATA.runs,run=inRun();if(run&&drun!==runs[RUN]){drun=runs[RUN];if(dwant==null&&!dpick)dsel=null;else if(dsel&&!rdocs().list.some(x=>x.d.path===dsel)){dsel=null;dpick=false}}
  const vis=dvis(),has=all.length>0||vis.length>0||run;$("dcV").hidden=!runs.length;$("dcBody").hidden=!has;$("dcNone").hidden=has;if(!has)return;
  if(runs.length){$("dcView").innerHTML=[["run","이 검사에 쓰인 문서",rdocs().list.filter(x=>x.d.miss||x.use.length).length],["all","전체 문서",all.length]].map(([k,l,n])=>`<button class="chip" type="button" data-k="${k}" aria-pressed="${dview===k}">${l}<em>${n}</em></button>`).join("");
   $("dcRunL").hidden=!run;$("dcRun").innerHTML=runs.map((r,k)=>`<option value="${k}"${k===RUN?" selected":""}>${esc(r.name)}</option>`).join("")}
  const wait=vis.filter(x=>!x.d.miss&&!DR[x.d.path]).length;
  /* 사람이 고르기 전에는 다 읽은 뒤 맨 위(가장 문제인) 문서를 연다 */
  let cur=vis.find(x=>x.d.path===dsel);if(!cur||(!dpick&&!wait)){const c=vis[0];if(c&&c.d.path!==dsel){dsel=c.d.path;dpg=null}cur=c}
  const sum=k=>vis.reduce((a,x)=>a+x[k],0),rel=new Set(vis.flatMap(x=>{const h=hard(x.d);return x.use.filter(q=>h.some(p=>q.gold.includes(p.page)||q.bot.includes(p.page))).map(q=>q.id+"\n"+q.q)})).size;
  const gone=vis.filter(x=>x.d.miss).length,none=gone===vis.length;
  $("dcMini").innerHTML=[[vis.length,(run?"문서":"보이는 문서")+(gone?` · PC에 없음 ${gone}개`:"")],[none?"–":sum("bad"),"못 읽는 쪽"],[none?"–":sum("pic"),"그림이 많은 쪽"],[none?"–":rel,"관련 질문"]].map(([b,l])=>`<div><b>${b}</b><span>${l}</span></div>`).join("");
  $("dcn").hidden=(run?rdocs().list.length:all.length)<=DSHOW;
  $("dcMore").textContent=[!run&&all.length>DSHOW?`${all.length}개 중 ${vis.length}개를 보여요. 질문이 근거로 쓴 문서가 먼저 나와요.`:"",wait&&window.pywebview?`${vis.length}개 중 ${vis.length-wait}개를 확인했어요. 나머지를 읽는 중이에요.`:""].filter(Boolean).join(" ");
  $("dcNo").textContent=run&&rdocs().none?`질문 ${rdocs().none}개는 시험지에 근거 문서 이름이 없어서 여기서 확인할 수 없어요.`:"";
  $("dcList").classList.toggle("long",vis.length>DSHOW);put("dcList",vis.map(x=>{const r=DR[x.d.path];return`<li><button type="button" data-p="${esc(x.d.path)}" aria-pressed="${x===cur}"><span>${esc(x.d.name)}${DNEW.has(x.d.path)?'<span class="dnew">방금 추가</span>':""}</span><span class="m">${r&&r.pages?r.pages.length+"쪽":""}</span><span class="m">질문 ${x.u}개</span><span>${dst(x)}</span></button></li>`}).join("")||`<li class="m">${dname?"이름이 맞는 문서가 없어요.":"이 검사에는 근거 문서가 적혀 있지 않아요. 전체 문서에서 볼 수 있어요."}</li>`);
  $("dcName").textContent=cur?cur.d.name:"";document.querySelector("#v-docs .dcgrid").hidden=!cur;if(!cur){if(!again)dload();return}
  const d=cur.d,r=DR[dsel],see=()=>$("dcName").scrollIntoView({block:"start"});$("dcq").hidden=!r||!r.pages;
  if(!r||r.error){put("chunks",`<p class="dcmsg">${d.miss?'이 문서가 PC에 없어서 볼 수 없어요. 오른쪽 위 "문서 추가"로 같은 이름의 PDF를 넣어 주세요.':r?esc(r.error)+". 다른 프로그램에서 열리는 파일인지 확인해 주세요.":window.pywebview?"읽는 중이에요.":"쪽 미리보기는 marker ui 창에서 볼 수 있어요."}</p>`);
   const show=d.miss||r;$("chunkD").hidden=!show;if(show)put("chunkD",`<div class="dh"><span>이 문서를 쓴 질문</span></div><div class="db">${uses(cur.use,null)}</div>`);if(dwant!=null){setTimeout(see);if(show)dwant=null}if(!again)dload();return}
  let go=false;if(dwant!=null){const w=dwant;dwant=null;go=true;dmiss=w>0&&!r.pages.some(p=>p.page===w)?`이 문서는 ${r.pages.length}쪽까지라서 ${w}쪽이 없어요. 시험지의 쪽 번호를 확인해 주세요.`:"";if(w>0)dpg=w}
  if(!r.pages.some(p=>p.page===dpg)){const h=hard(d);dpg=(h.find(p=>on(cur.use,p.page).length)||r.pages.find(p=>on(cur.use,p.page).length)||h[0]||r.pages[0]||{}).page}
  const ql=dq.trim().toLowerCase(),ps=r.pages.filter(p=>!ql||p.text.toLowerCase().includes(ql)),top=$("chunks").scrollTop,tag=p=>p.ocr?`<span class="ocr">${pic(p)?"그림 많음":"못 읽음"}</span>`:"";
  put("chunks",ps.map(p=>{const n=on(cur.use,p.page).length,at=ql?Math.max(0,p.text.toLowerCase().indexOf(ql)-20):0;return`<button type="button" class="chunk" data-c="${p.page}" aria-pressed="${p.page===dpg}"><span class="id">${p.page}쪽${tag(p)}</span><span class="tx">${esc(p.text.slice(at,at+160).replace(/\s+/g," "))||"(읽은 글자 없음)"}</span><span class="u">${n?"질문 "+n:""}</span></button>`}).join("")||'<p class="dcmsg">찾는 글자가 있는 쪽이 없어요.</p>');$("chunks").scrollTop=top;
  const p=r.pages.find(x=>x.page===dpg);$("chunkD").hidden=!p;if(p){const us=on(cur.use,p.page),bad=us.some(x=>x.run!=null&&x.gold.includes(p.page)&&wrong(x.verdict));
  put("chunkD",`<div class="dh"><span>${p.page}쪽${tag(p)}</span><button type="button" class="tbtn" disabled>쪽 그림 (준비 중)</button></div><div class="db">${dmiss?`<p class="dcwho">${dmiss}</p>`:""}${bad?`<p class="dcwho" id="dcWho">${p.ocr?"틀린 답의 정답 쪽인데 글자가 빠졌을 수 있어요. <b>문서 탓일 수 있으니</b> 원본 PDF를 확인해 보세요.":"틀린 답의 정답 쪽인데 글자는 읽혔어요. 아래 글에 정답이 있으면 <b>봇이 틀렸을 가능성이 커요.</b>"}</p>`:""}<div class="blk"><div class="lb"><span>MARKER가 읽은 글</span></div>${p.ocr?`<p class="note" style="color:var(--amber)">${esc(p.why.join(", "))}. 글자가 빠졌을 수 있어요. 그림에서 글자를 읽는 기능은 준비 중이에요.</p>`:""}<div class="dctext" tabindex="0">${esc(p.text)||"(읽은 글자 없음)"}</div></div>
   <div class="blk"><div class="lb"><span>이 쪽을 근거로 쓴 질문</span><span>${us.length}</span></div>${uses(us,p.page)}</div></div>`)}
  if(go)setTimeout(()=>{const c=$("chunks").querySelector("[aria-pressed=true]"),b=$("chunks");if(c)b.scrollTop+=c.getBoundingClientRect().top-b.getBoundingClientRect().top;see()});
  if(!again)dload()};
 const dgo=(p,pick)=>{dsel=p;dpick=pick;dpg=null;dmiss="";dq=$("dcq").value="";$("chunks").scrollTop=0};
 /* 결과의 "정답 쪽"에서: 지금 검사의 그 문서 · 그 쪽. page가 null이면 문서만 연다 */
 window.openDoc=(src,page)=>{dview="run";dname=$("dcn").value="";const l=rdocs().list,x=l.find(x=>dnorm(x.d.name)===dnorm(src))||l.find(x=>dhit(x.d,src));if(x)dgo(x.d.path,true);drun=DATA.runs[RUN];dwant=page==null?0:page;location.hash="docs"};
 $("dcView").addEventListener("click",e=>{const b=e.target.closest(".chip");if(!b||b.dataset.k===dview)return;dview=b.dataset.k;dname=$("dcn").value="";dgo(null,false);$("dcList").scrollTop=0;drawDocs()});
 $("dcRun").addEventListener("change",e=>{loadRun(+e.target.value);dname=$("dcn").value="";dgo(null,false);drawDocs()});
 $("dcAdd").addEventListener("click",async()=>{const api=window.pywebview&&window.pywebview.api,b=$("dcAdd"),m=$("dcAddM");if(!api||b.disabled)return;b.disabled=true;try{const r=await api.add_documents();if(!r)return;
  DATA.documents=r.documents;r.added.forEach(p=>{delete DR[p];DNEW.add(p)});m.innerHTML=[r.added.length?`${r.added.length}개를 넣었어요. 목록 맨 위에 있어요.`:"",r.same.length?`${esc(r.same.map(x=>x.name).join(", "))}: 이미 있는 문서예요.`:""].filter(Boolean).map(x=>`<span>${x}</span>`).concat(r.errors.map(x=>`<span class="bad">${esc(x.name)}: ${esc(x.error)}</span>`)).join("<br>");
  const f=r.added[0]||(r.same[0]||{}).path;if(f){if(!r.added.length&&inRun()&&!rdocs().list.some(x=>x.d.path===f))dview="all",dname=$("dcn").value=DOCS().find(d=>d.path===f).name;else dname=$("dcn").value="";dgo(f,true)}drawDocs()}
  catch(e){m.innerHTML='<span class="bad">문서를 넣지 못했어요. 다시 해 주세요.</span>'}finally{b.disabled=false}});
 $("dcList").addEventListener("click",e=>{const b=e.target.closest("[data-p]");if(b&&b.dataset.p!==dsel){dgo(b.dataset.p,true);drawDocs()}});
 $("chunks").addEventListener("click",e=>{const b=e.target.closest(".chunk");if(b){dpg=+b.dataset.c;dmiss="";drawDocs()}});
 $("chunkD").addEventListener("click",e=>{const b=e.target.closest(".go");if(!b)return;if(b.dataset.s){cs=+b.dataset.s;qf="all";location.hash="questions"}else{if(+b.dataset.r!==RUN)loadRun(+b.dataset.r);R.filter="all";R.jump=+b.dataset.i;R.page=Math.floor(R.jump/10);location.hash="results"}});
 $("dcq").addEventListener("input",e=>{dq=e.target.value;drawDocs()});}
""",
)

# 비교: 다른 화면처럼 짧은 설명 한 줄. 자세한 설명은 ?를 눌러서 본다
rep('<div class="ph1"><div class="cmpT">', '<div class="ph1"><div><div class="cmpT">')
rep_re(
    r"조심해 주세요\.</span></span></span></div>",
    "조심해 주세요.</span></span></span></div><p>두 검사를 나란히 놓고 달라진 답을 봐요.</p></div>",
)
rep(
    'aria-label="이 화면 설명" aria-describedby="tCmp"',
    'aria-label="이 화면 설명" aria-expanded="false" aria-controls="tCmp"',
)
rep('<span class="tip" role="tooltip" id="tCmp">', '<span class="tip" id="tCmp">')
rep(
    ".tq:hover>.tip,.tq:focus-within>.tip{display:block}.tq.off>.tip{display:none}",
    ".tq.on>.tip{display:block}.tq.on>button{background:var(--ink);border-color:var(--ink);color:var(--bg)}",
)
rep(
    ".tq>button{all:unset;box-sizing:border-box;cursor:help;",
    ".tq>button{all:unset;box-sizing:border-box;cursor:pointer;",
)
rep(
    "word-break:keep-all;display:none;pointer-events:none}",
    "word-break:keep-all;display:none}",
)
rep_re(
    r'/\* 네모 "\?" 설명은 Esc로.*?classList\.remove\("off"\)\)\)\);',
    """/* 네모 "?" 설명: 누르면 열리고, 다시 누르거나 바깥을 누르거나 Esc면 닫힌다 */
{const tq=(q,on)=>{q.classList.toggle("on",on);q.querySelector("button").setAttribute("aria-expanded",on)},shut=x=>document.querySelectorAll(".tq.on").forEach(q=>q!==x&&tq(q,false));
document.addEventListener("click",e=>{const q=e.target.closest(".tq");shut(q);if(q&&e.target.closest("button"))tq(q,!q.classList.contains("on"))});
document.addEventListener("keydown",e=>{if(e.key==="Escape")shut()});addEventListener("hashchange",()=>shut())}""",
)

# 옵션: 줄마다 이름과 설명은 왼쪽, 값은 오른쪽 끝. 켜고 끄는 것은 스위치. 바꾸면 바로 적용 · 저장된다 (확인 · 취소 없음)
rep(
    "</style>",
    """#opt .orow{grid-template-columns:minmax(0,1fr) auto;gap:6px 24px;align-items:center;padding:13px 0;border-bottom:1px solid var(--hair)}#opt .orow>.ol{min-width:0}#opt .ol label{font-size:13.5px;color:var(--ink)}#opt .ol small{display:block;margin-top:3px;color:var(--mute);font-size:12.5px;line-height:1.5;word-break:keep-all}
#opt .ctl{display:flex;justify-content:flex-end;max-width:340px;font-size:13px;color:var(--mute);text-align:right;overflow-wrap:anywhere}#opt .ctl:empty{display:none}#opt .orow select{width:auto;min-width:190px;max-width:260px;text-align:left}#opt .ctl kbd{font:12px "JetBrains Mono",var(--ff),monospace;border:1px solid var(--hair2);border-radius:4px;padding:1px 6px;background:var(--bg2);color:var(--ink);white-space:nowrap}
#opt .soon{display:inline-block;margin-left:8px;padding:1px 8px;border-radius:9px;background:var(--bg3);color:var(--mute);font-size:11.5px;line-height:1.5;white-space:nowrap}#opt .ogrp{margin-top:24px;font-size:13.5px;font-weight:600;color:var(--ink)}#opt .ogrp:first-child{margin-top:14px}#opt .ogrp::after{display:none}
.sw{position:relative;display:block;width:36px;height:20px;flex:none}.sw input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}.sw i{display:block;height:100%;border-radius:10px;background:var(--dim);pointer-events:none;transition:background .15s}.sw i::after{content:"";position:absolute;top:2px;left:2px;width:16px;height:16px;border-radius:50%;background:#fff;transition:transform .15s}.sw input:checked+i{background:var(--good)}.sw input:checked+i::after{transform:translateX(16px)}.sw input:focus-visible+i{outline:2px solid var(--lime);outline-offset:2px}.sw input:disabled{cursor:not-allowed}.sw input:disabled+i{opacity:.35}@media(prefers-reduced-motion:reduce){.sw i,.sw i::after{transition:none}}
#onav button{display:flex;align-items:center;gap:10px;padding:8px 10px}#onav svg{flex:none;color:var(--mute)}#onav [aria-selected=true] svg{color:inherit}
@media(max-width:760px){#opt .orow{grid-template-columns:minmax(0,1fr) auto}}
</style>""",
)
rep_re(
    r" const chk=\(k,l\)=>.*?\n const num=.*?\n const txt=.*?\n",
    """ const swi=(k,l)=>`<span class="sw"><input type="checkbox" role="switch" ${k?`data-k="${k}"`:"disabled"} aria-label="${l}"><i></i></span>`;
""",
)
rep(
    ',soon=val(T({en:"Coming soon",ko:"준비 중"}));',
    ',SOON=`<span class="soon">${T({en:"Coming soon",ko:"준비 중"})}</span>`;\n /* 한 줄: [이름, 오른쪽 값이나 조작, 설명, 준비 중인가] */',
)
rep(
    'chk("compact",{en:"Compact rows in lists and tables",ko:"목록과 표를 촘촘하게 보기"}),null]',
    'swi("compact","촘촘하게 보기"),{en:"Compact rows in lists and tables",ko:"목록과 표의 줄 간격을 좁혀요."}]',
)
rep('{en:"Density",ko:"밀도"}', '{en:"Compact view",ko:"촘촘하게 보기"}')
rep(
    '[{en:"Connection test",ko:"연결 테스트"},soon,null]',
    '[{en:"Connection test",ko:"연결 테스트"},"",{en:"Checks that the key works.",ko:"키가 제대로 되는지 눌러서 확인해요."},true]',
)
rep(
    'soon,{en:"For documents with many images or tables.",ko:"그림이나 표가 많은 문서를 읽을 때 쓸 키예요."}]',
    '"",{en:"For documents with many images or tables.",ko:"그림이나 표가 많은 문서를 읽을 때 쓸 키예요."},true]',
)
rep(
    'soon,{en:"A small judge model. It will look before the LLM from m6.",ko:"작은 채점 모델이에요. m6부터 LLM보다 먼저 볼 예정이에요."}]',
    '"",{en:"A small judge model that will look before the LLM.",ko:"작은 채점 모델이에요. 나중에 LLM보다 먼저 답을 볼 거예요."},true]',
)
rep(
    'val(T({en:"Set in each bot file (timeout_sec)",ko:"봇 파일마다 따로 (timeout_sec)"})),null]',
    'val(T({en:"Per bot",ko:"봇마다 따로"})),{en:"Change it in New check.",ko:"새 검사 화면에서 봇마다 바꿔요."}]',
)
rep(
    'soon,{en:"Questions are asked one at a time for now.",ko:"지금은 질문을 하나씩 차례로 물어요."}]',
    '"",{en:"Questions are asked one at a time for now.",ko:"지금은 질문을 하나씩 차례로 물어요."},true]',
)
rep(
    'val(T({en:"Up to 3 tries, or max_attempts in the bot file",ko:"3번까지, 봇 파일의 max_attempts로 바꿈"})),null]',
    'val(T({en:"Up to 3 tries",ko:"3번까지"})),{en:"Change max_attempts in the bot file.",ko:"봇 파일의 max_attempts로 바꿔요."}]',
)
rep(
    'soon,{en:"There is no automatic stop yet.",ko:"아직은 비용이 커져도 저절로 멈추지 않아요."}]',
    '"",{en:"There is no automatic stop yet.",ko:"아직은 비용이 커져도 저절로 멈추지 않아요."},true]',
)
rep(
    'val(T({en:"Marked in Documents",ko:"문서 화면에 OCR 필요로 표시"})),{en:"OCR itself is not built in yet.",ko:"OCR 자체는 아직 없어요."}]',
    '"",{en:"Marked in Documents. OCR itself is not built in yet.",ko:"문서 화면에 \\"못 읽음\\"으로 표시해요. 그림에서 글자를 읽는 기능은 아직 없어요."}]',
)
rep_re(
    r'`<span>\$\{T\((\{en:"Documents and results stay.*?\})\)\}</span>`,null\]',
    '"",{en:"Documents and results stay on this machine. Questions go to the bot you test. With AI judging, the text being judged also goes to OpenAI.",ko:"문서와 결과는 이 PC에만 남아요. 질문은 검사할 봇으로 가고, AI로 채점하면 채점할 글이 OpenAI로도 가요."}]',
)
rep(
    '[{en:"De-identify",ko:"개인정보 가리기"},soon,',
    '[{en:"De-identify",ko:"개인정보 가리기"},swi(null,"개인정보 가리기 · 준비 중"),',
)
rep(
    '개인정보가 든 문서나 질문은 쓰지 마세요."}]',
    '개인정보가 든 문서나 질문은 쓰지 마세요."},true]',
)
rep(
    'val(T({en:"Question and answer text is kept in the runs folder",ko:"질문과 답 원문이 결과 폴더에 남아요"})),null]',
    '"",{en:"Question and answer text is kept in the runs folder.",ko:"질문과 답 원문이 결과 폴더에 남아요."}]',
)
rep(
    '{en:"When a check ends",ko:"검사가 끝나면"},soon,{en:"System notification and sound.",ko:"시스템 알림과 소리예요."}]',
    '{en:"When a check ends",ko:"검사가 끝나면 알리기"},swi(null,"검사가 끝나면 알리기 · 준비 중"),{en:"System notification and sound.",ko:"시스템 알림과 소리로 알려 줘요."},true]',
)
rep('[null,[[{en:"Shortcuts",ko:"단축키"},`<table class="keys">${[[', "[null,[...[[")
rep_re(
    r'"Tab"\]\]\.map\(r=>`<tr>.*?</table>`,null\]\]\]\]\}',
    '"Tab"]].map(r=>[r[0],`<kbd>${r[1]}</kbd>`,null]),[{en:"Pause or resume",ko:"일시정지 · 계속"},"",null,true],[{en:"Re-judge",ko:"다시 채점"},"",null,true]]]]}',
)
rep(
    '[{en:"Updates",ko:"업데이트"},soon,null]',
    '[{en:"Updates",ko:"업데이트"},"",null,true]',
)
rep(
    ' const opt=$("opt"),body=$("obody"),nav=$("onav");',
    """ const opt=$("opt"),body=$("obody"),nav=$("onav");
 const NI={appearance:'<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>',models:'<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 9h6v6H9zM9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',run:'<circle cx="12" cy="12" r="10"/><path d="m10 8 6 4-6 4z"/>',data:'<path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-8l-2-3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"/>',privacy:'<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',notify:'<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a2 2 0 0 0 3.4 0"/>',keymap:'<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 9h.01M10 9h.01M14 9h.01M18 9h.01M7 15h10"/>',about:'<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>'};
 const nic=k=>`<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${NI[k]}</svg>`;""",
)
rep(
    'aria-selected="${s.id===page}">${hl(',
    'aria-selected="${s.id===page}">${nic(s.id)}${hl(',
)
rep(
    '`<div class="orow"><label>${hl(T(r[0]),q.trim())}</label><div class="ctl">${r[1]}${r[2]?(typeof r[2]==="string"?r[2]:`<small>${T(r[2])}</small>`):""}</div></div>`',
    '`<div class="orow"><div class="ol"><label>${hl(T(r[0]),q.trim())}</label>${r[3]?SOON:""}${r[2]?`<small>${T(r[2])}</small>`:""}</div><div class="ctl">${r[1]}</div></div>`',
)
rep(
    'else if(el.type==="checkbox")el.checked=!!v;else el.value=v});\n  $("optApply").disabled=!dirty()}',
    'else{if(el.type==="checkbox")el.checked=!!v;else el.value=v;if(!el.hasAttribute("aria-label"))el.setAttribute("aria-label",el.closest(".orow").querySelector("label").textContent)}})}',
)
rep(" const dirty=()=>JSON.stringify(cur)!==JSON.stringify(saved);\n", "")
rep(
    'applyLook(cur);$("optApply").disabled=!dirty();if(k==="lang")draw()};',
    'applyLook(cur);if(!first)commit();if(k==="lang")draw()};',
)
rep(
    '$("optX").hidden=f;$("optCancel").hidden=f;$("optOK").textContent=T(f?UI.start:UI.ok);',
    '$("optX").hidden=f;opt.querySelector(".dlgf").hidden=!f;',
)
rep(
    'if(api)api.save_look(saved);return false};\n $("optT")',
    'if(api)api.save_look(saved)};\n $("optT")',
)
rep(
    ' $("optCancel").textContent=T(UI.cancel);$("optApply").textContent=T(UI.apply);$("optReset").textContent=T(UI.reset);\n',
    ' $("optOK").textContent=T(UI.start);$("optReset").textContent=T(UI.reset);\n',
)
rep(
    '$("optCancel").addEventListener("click",close);\n $("optApply").addEventListener("click",()=>{if(!commit())draw()});\n $("optOK").addEventListener("click",()=>{if(!commit())opt.hidden=true});',
    '\n $("optOK").addEventListener("click",()=>{commit();opt.hidden=true});',
)
rep(
    '<button type="button" class="tbtn" id="optCancel"></button><button type="button" class="tbtn" id="optApply" disabled></button>',
    "",
)
rep('ok:{en:"OK",ko:"확인"},', "")
rep('cancel:{en:"Cancel",ko:"취소"},apply:{en:"Apply",ko:"적용"},', "")

# 글자 선택: 글은 끌어서 고르고 복사한다 (창은 dashboard의 text_select). 버튼 · 메뉴는 끌어도 안 골라진다.
# 줄 전체가 눌리는 목록에서는, 끌어서 글자를 골랐으면 누른 것으로 치지 않는다 (키보드로 누른 click은 detail이 0)
rep(
    "</style>",
    """button,.btn,.tbtn,.chip,.pg,.side,.sw,summary,.status,.tbl th,.qtab th{-webkit-user-select:none;user-select:none}.rq,.qi,.chunk,.dlist button,#qrows button{-webkit-user-select:text;user-select:text}
</style>""",
)
rep(
    "function route(){",
    "const dragged=e=>e.detail>0&&!!String(getSelection());\nfunction route(){",
)
rep(
    'if(!el||(String(getSelection())&&!e.target.closest(".rq")))return;',
    "if(!el||dragged(e))return;",
)
rep(
    'if(r&&!String(getSelection()))r.classList.toggle("open")',
    'if(r&&!dragged(e))r.classList.toggle("open")',
)
rep(
    'if(!tr||!e.target.closest(".go")&&String(getSelection()))return;',
    'if(!tr||dragged(e)&&!e.target.closest(".go"))return;',
)
rep("if(!tr||String(getSelection()))return;", "if(!tr||dragged(e))return;")
rep(
    'const b=e.target.closest(".qi");if(!b)return;',
    'const b=e.target.closest(".qi");if(!b||dragged(e))return;',
)
rep(
    'const b=e.target.closest("[data-p]");if(b&&b.dataset.p!==dsel){dgo',
    'const b=e.target.closest("[data-p]");if(b&&!dragged(e)&&b.dataset.p!==dsel){dgo',
)
rep(
    'const b=e.target.closest(".chunk");if(b){dpg=',
    'const b=e.target.closest(".chunk");if(b&&!dragged(e)){dpg=',
)

# 왼쪽 메뉴: 로고와 첫 메뉴 사이를 띄워 묶음을 조금 내리고, 메뉴끼리는 조금 더 붙인다. 접어도 아이콘 높이는 같다
rep(".app .menu{margin-top:0}", ".app .menu{margin-top:12px}.app .menu a{height:34px}")

# 눌렀을 때 테두리는 한 색 (밝은 테마는 버튼 초록, 어두운 테마는 형광). 칸은 두께도 같다
# 펼친 목록은 base-select로 직접 칠한다 (Chrome · Edge 135부터). 모르는 브라우저는 원래 목록이 뜬다
rep(
    "</style>",
    """:focus-visible{outline-color:var(--lime)!important}button:focus-visible{outline-style:solid!important;outline-width:2px}:is(input:not([type=checkbox],[type=radio]),select,textarea):focus-visible{border-color:var(--lime)!important;outline:1.5px solid var(--lime)!important;outline-offset:-1px!important}
@supports (appearance:base-select){:root select,:root ::picker(select){appearance:base-select}:root select{align-items:center;white-space:nowrap;overflow:hidden;min-block-size:0}:root select:is(:focus,:open){border-color:var(--lime);outline:1.5px solid var(--lime);outline-offset:-1px}select::picker-icon{display:none}::picker(select){box-sizing:border-box;margin:4px 0;padding:4px;background:var(--bg);color:var(--ink);border:1px solid var(--hair2);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.18);max-height:min(320px,60vh);overflow:auto}
select option{min-height:0;padding:7px 10px;border-radius:5px;font:13.5px/1.4 var(--ff);white-space:normal;overflow-wrap:anywhere}select option::checkmark{display:none}select option:is(:hover,:focus-visible){background:var(--bg3)}select option:focus-visible{outline-offset:-2px!important}select option:checked{background:var(--lime);color:#111}:root[data-theme=light] select option:checked{color:#fff}select option:disabled{color:var(--dim)}}
</style>""",
)

# 닫힌 목록에서 위아래 키: 윈도의 원래 select처럼 펼치지 않고 값을 바로 바꾼다 (맥은 원래 펼친다). Alt를 누르면 펼친다
rep(
    "const dragged=",
    """if(CSS.supports("appearance:base-select")&&!/Mac/.test(navigator.platform))document.addEventListener("keydown",e=>{const s=e.target;let d={ArrowDown:1,ArrowUp:-1,End:2,Home:-2}[e.key];if(!d||s.tagName!=="SELECT"||e.altKey||e.ctrlKey||e.metaKey||s.matches(":open"))return;e.preventDefault();let i=d===2?s.options.length-1:d===-2?0:s.selectedIndex+d;d=Math.abs(d)===2?-d/2:d;while(s.options[i]&&(s.options[i].disabled||s.options[i].parentElement.disabled))i+=d;if(!s.options[i]||i===s.selectedIndex)return;s.selectedIndex=i;for(const n of["input","change"])s.dispatchEvent(new Event(n,{bubbles:true}))},true);
const dragged=""",
)

# 옵션 검색칸: 돋보기를 안내 글자에서 빼서 왼쪽에 고정한다 (커서와 겹치지 않고, 글자를 써도 남는다)
rep('placeholder="⌕ "+T(UI.search)', "placeholder=T(UI.search)")
rep(
    "</style>",
    """.dlg .otree input{padding-left:32px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23878780' stroke-width='2' stroke-linecap='round'%3E%3Ccircle cx='11' cy='11' r='7'/%3E%3Cpath d='m20 20-4-4'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:10px center;background-size:14px}
</style>""",
)

# 검색칸의 지우기 ✕는 브라우저 기본 파랑 대신 회색
rep(
    "</style>",
    """input::-webkit-search-cancel-button{appearance:none;-webkit-appearance:none;width:14px;height:14px;cursor:pointer;background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23878780' stroke-width='2' stroke-linecap='round'%3E%3Cpath d='M6 6l12 12M18 6 6 18'/%3E%3C/svg%3E") center/contain no-repeat}
</style>""",
)

# 왼쪽 메뉴 맨 위: 네모 + 글자 대신 K가 체크인 글자. 메뉴를 접으면 체크만 보인다
# 체크 색은 테마를 따라간다 (밝으면 초록, 어두우면 형광)
rep(
    "\n.brand i{width:12px;height:12px;background:var(--lime)}",
    "",
)
rep(
    '.folded .fold::before{content:"";width:12px;height:12px;background:var(--lime)}',
    '.folded .fold::before{content:"";width:18px;height:20px;background:var(--lime);'
    "clip-path:polygon(0 33.3%,24.2% 57.8%,65.9% 0,100% 0,27.8% 100%,0 71.9%)}",
)
rep(
    '<div class="brand"><i></i><span>MARKER</span>',
    '<div class="brand"><span><svg role="img" aria-label="MARKER" viewBox="0 0 4119 710">'
    '<path fill="currentColor" d="M0 710V0H203L384 517L564 0H767V710H615V250L448 708H318L152 250V710H0ZM838 710 1094 0H1274L1530 710H1372L1320 559H1047L995 710H838ZM1090 434H1278L1184 160L1090 434ZM1601 710V0H1912Q1990 0 2047 26Q2104 52 2136 100Q2167 147 2167 212Q2167 277 2132 322Q2098 367 2042 384Q2147 399 2156 506L2174 710H2019L2006 530Q2003 489 1980 470Q1958 450 1904 450H1753V710H1601ZM1753 323H1895Q1950 323 1980 298Q2011 272 2011 225Q2011 177 1980 152Q1949 128 1890 128H1753V323ZM2270 0H2420V710H2270V0ZM2584 539 2670 404 2874 710H2698L2584 539ZM2946 710V0H3440V128H3098V291H3428V417H3098V582H3448V710H2946ZM3546 710V0H3857Q3935 0 3992 26Q4049 52 4080 100Q4112 147 4112 212Q4112 277 4078 322Q4043 367 3987 384Q4092 399 4101 506L4119 710H3964L3951 530Q3948 489 3926 470Q3903 450 3849 450H3698V710H3546ZM3698 323H3840Q3895 323 3926 298Q3956 272 3956 225Q3956 177 3925 152Q3894 128 3835 128H3698V323Z"/>'
    '<path fill="var(--lime)" d="M2448 168 2556 292 2742 0H2894L2572 505L2448 363V168Z"/></svg></span>',
)
rep(
    "</style>",
    """.brand span svg{display:block;height:13px;width:auto}
</style>""",
)

# 검사 목록: 끝난 검사의 점은 초록 (회색이면 꺼진 것처럼 보임, 12/26)
rep(
    '<td><span class="st">완료</span></td>',
    '<td><span class="st ok">완료</span></td>',
)
# 시험지가 비었을 때 안내 글이 마지막 칸(› 화살표) 모양을 물려받아 크게 오른쪽으로 밀리던 것
rep(
    '<tr><td style="color:var(--mute)">질문 파일이 없어요. data/ 아래에 질문 파일(JSONL, 한 줄에 id · text · gold_answer)을 두세요.</td></tr>',
    '<tr><td class="none" colspan="5"><b>아직 시험지가 없어요</b>'
    "질문 파일(JSONL)을 data/ 폴더에 넣으면 여기에 보여요. 한 줄에 id · text · gold_answer를 적어요.</td></tr>",
)
rep(
    "</style>",
    """.st.ok::before{background:var(--good)}
.qsgrid:has(.none){display:block}.qsgrid:has(.none) :is(.qsets,.phd){display:none}
.qtab td.none{width:auto;padding:28px 0;border:0;text-align:left;font-size:14px;line-height:1.6;color:var(--mute)}
.qtab td.none b{display:block;margin-bottom:4px;font-size:16px;font-weight:600;color:var(--ink)}
</style>""",
)
# 검사 목록: 골라서 지우기 (12/26). 폴더는 지우지 않고 data/runs/.trash로 옮긴다 (dashboard.trash_run)
# 단추는 표 머리줄 끝에 띄워 둔다 (나왔다 사라져도 표가 안 밀리게)
rep(
    '<th class="r">파일 시각</th><th></th>',
    '<th class="r">파일 시각</th><th class="rdel">'
    '<button type="button" id="rDel" hidden></button></th>',
)
# 지우기 전에 한 번 더 묻는 창
rep(
    '  <div class="scrim" id="qwin" hidden>',
    """  <dialog class="ask" id="rAsk" aria-labelledby="rAskT" aria-describedby="rAskP">
    <h2 id="rAskT"></h2><ul class="mono" id="rAskL"></ul>
    <p id="rAskP">목록에서 빠지고, 파일은 data/runs/.trash 폴더로 옮겨 둬요.</p>
    <div class="acts"><button type="button" class="btn" id="rNo" autofocus>취소</button><button type="button" class="btn" id="rYes">삭제</button></div>
  </dialog>
  <div class="scrim" id="qwin" hidden>""",
)
# 체크 칸이 앞에 생겨서 채점기 칸은 네 번째
rep(
    "#v-checks .tbl td:nth-child(3){white-space:nowrap}",
    "#v-checks .tbl td:nth-child(4){white-space:nowrap}",
)
rep(
    '<div class="acts"><a class="btn" href="#setup">새 검사 만들기 →</a></div>',
    '<div class="acts"><span id="rMsg" role="status"></span>'
    '<a class="btn" href="#setup">새 검사 만들기 →</a></div>',
)
rep(
    '<table class="tbl"><thead><tr><th>검사</th><th>봇</th>',
    '<table class="tbl" id="runsT"><thead><tr>'
    '<th class="ckc"><input type="checkbox" id="rAll" aria-label="모두 고르기"></th><th>검사</th><th>봇</th>',
)
rep(
    "판정 파일 하나가 검사 하나예요.</p>",
    "판정 파일 하나가 검사 하나예요. 지운 검사는 data/runs/.trash 폴더로 옮겨 둬요.</p>",
)
rep(
    '<tr><td colspan="8">아직 검사가 없어요.', '<tr><td colspan="9">아직 검사가 없어요.'
)
rep(
    'data-k="${k}"><td class="mono">${esc(r.name)}</td>',
    'data-k="${k}"><td class="ckc"><input type="checkbox" aria-label="${esc(r.name)} 고르기"></td>'
    '<td class="mono">${esc(r.name)}</td>',
)
rep(
    '$("runs").addEventListener("click",e=>{const tr=',
    """/* 검사 지우기: 고른 폴더를 data/runs/.trash로 옮긴다. 지우기 전에 한 번 더 묻는다 */
const rPick=()=>[...document.querySelectorAll("#runs .ckc input")].map((c,i)=>c.checked?i:-1).filter(i=>i>=0);
function rSel(){const can=!!(window.pywebview&&window.pywebview.api)&&DATA.runs.length>0,n=can?rPick().length:0,a=$("rAll");$("runsT").classList.toggle("ckon",can);a.checked=n>0&&n===DATA.runs.length;a.indeterminate=n>0&&!a.checked;$("rDel").hidden=!n;$("rDel").textContent=n+"개 삭제"}
function rSwap(r,msg){if(r.data){Object.assign(DATA,{runs:r.data.runs,answersFile:r.data.answersFile,labelsFile:r.data.labelsFile});delete $("cA").dataset.n;if(DATA.runs.length)loadRun(0);runsTable();$("mRuns").textContent=DATA.runs.length}
 $("rMsg").textContent=[r.n?msg:"",r.error||""].filter(Boolean).join(" ");rSel();runBar()}
let rBusy=false;const rCall=async f=>{if(rBusy)return;rBusy=true;try{await f(window.pywebview.api)}catch(e){$("rMsg").textContent="하지 못했어요. 창을 다시 열어 주세요."}finally{rBusy=false}};
$("rAll").addEventListener("change",e=>{document.querySelectorAll("#runs .ckc input").forEach(c=>c.checked=e.target.checked);rSel()});$("runs").addEventListener("change",rSel);
$("rDel").addEventListener("click",()=>{const n=rPick().map(i=>DATA.runs[i].name);if(rBusy||!n.length)return;$("rAskT").textContent=`검사 ${n.length}개를 정말 삭제할까요?`;$("rAskL").replaceChildren(...n.slice(0,5).concat(n.length>5?[`외 ${n.length-5}개`]:[]).map(x=>Object.assign(document.createElement("li"),{textContent:x})));$("rAsk").showModal()});
$("rNo").addEventListener("click",()=>$("rAsk").close());
$("rYes").addEventListener("click",()=>{$("rAsk").close();rCall(async api=>{const r=await api.delete_runs(rPick().map(i=>({i,name:DATA.runs[i].name})));rSwap(r,r.n+"개를 삭제했어요.")})});
addEventListener("pywebviewready",()=>{if(DATA)rSel()});
$("runs").addEventListener("click",e=>{if(e.target.closest(".ckc")){if(e.target.tagName!=="INPUT")e.target.querySelector("input").click();return}const tr=""",
)
rep(
    'loadRun(0);runsTable();$("mRuns").textContent=DATA.runs.length;\n  M.textContent=',
    'loadRun(0);runsTable();rSel();$("rMsg").textContent="";$("mRuns").textContent=DATA.runs.length;\n  M.textContent=',
)
rep(
    "</style>",
    """.tbl .ckc{display:none;width:36px;padding-right:0}.tbl.ckon .ckc{display:table-cell}#v-checks .tbl:not(.ckon) .ckc+*{padding-left:10px}.ckc input{width:15px;height:15px;margin:0;vertical-align:-2px;accent-color:var(--lime);cursor:pointer}
.rdel{position:relative}.rdel button{all:unset;position:absolute;right:10px;bottom:5px;cursor:pointer;font-size:13px;line-height:1.4;text-decoration:underline;text-underline-offset:4px}.rdel button:focus-visible{outline:2px solid var(--lime);outline-offset:3px}
.rdel button[hidden]{display:none}#rDel{color:var(--red)}
.ask{width:min(420px,calc(100% - 48px));box-sizing:border-box;padding:24px;border:1px solid var(--hair2);border-radius:6px;background:var(--bg);color:var(--ink);box-shadow:0 16px 48px rgba(0,0,0,.35)}.ask::backdrop{background:rgba(0,0,0,.45)}.ask h2{margin:0;font-size:17px;font-weight:600}.ask ul{margin:14px 0;padding:0;list-style:none;font-size:13px;line-height:1.7;overflow-wrap:anywhere}.ask p{margin:0;font-size:13px;line-height:1.6;color:var(--mute)}.ask .acts{display:flex;justify-content:flex-end;gap:8px;margin-top:22px}#rNo{background:none;border:1px solid var(--hair2);color:var(--ink)}#rYes{background:var(--red);border-color:var(--red);color:#fff}:root:not([data-theme=light]) #rYes{color:#111}
#rMsg{font-size:13px;color:var(--mute)}
#runsT .r:not(:last-child){text-align:left}
#runsT tr>:is(:nth-child(6),:nth-child(7)):not([colspan]){text-align:center}
</style>""",
)

# ── 검사할 봇 (#346): 파일이 아니라 봇을 고른다. 연결 정보는 접어 두고, 봇 추가 창이 bots/에 설정 파일을 만든다 ──
rep(
    '<legend><span>봇</span><span class="mono" id="sBotF"></span></legend>\n'
    '          <label class="wide">봇 파일<select id="sBot"></select></label>\n'
    "          <label>연결 방식<select disabled><option>주소로 연결 (REST API)</option></select></label>\n",
    "<legend><span>봇</span></legend>\n"
    '          <div class="fld wide"><label for="sBotB" id="sBotL">검사할 봇 <i class="req">*</i></label>'
    '<div class="botrow"><div class="botpick" id="botPick"><select id="sBot" hidden></select><button type="button" id="sBotB" role="combobox" aria-haspopup="listbox" aria-controls="botPop" aria-expanded="false" aria-required="true" aria-labelledby="sBotL sBotT"><span id="sBotT"></span></button><div id="botPop" role="listbox" aria-labelledby="sBotL" hidden></div></div>'
    '<button type="button" class="tbtn" id="bNew">봇 추가</button></div>'
    '<small class="pbn" id="sBotM" role="status"></small></div>\n'
    '          <details class="conn wide" id="conn"><summary>연결 정보 '
    "<small>봇 주소 · 응답 대기 · 인증 정보</small></summary><div>\n"
    "          <label>연결 방식<select disabled><option>주소로 연결 (REST API)</option></select></label>\n",
)
rep(
    '<input class="mono" id="sHead" readonly></label>\n',
    '<input class="mono" id="sHead" readonly></label>\n'
    '          <p class="note wide">설정 파일 <span class="mono" id="sBotF"></span></p></div></details>\n',
)
rep(
    '<label for="sQ">질문 파일 <small>(JSONL · CSV, 한 줄에 질문 + 정답)</small></label>',
    '<label for="sQ">시험지 <i class="req">*</i> <small>(질문 파일 JSONL · CSV, 한 줄에 질문 + 정답)</small></label>',
)
rep('<input class="mono" id="sQ" ', '<input class="mono" id="sQ" aria-required="true" ')
rep(
    '아래 <span class="mono">marker run</span> 명령과 똑같이 돌아요.</p></div></div>\n      <form',
    '아래 <span class="mono">marker run</span> 명령과 똑같이 돌아요. '
    '<i class="req">*</i> 표시는 꼭 필요한 칸이에요.</p></div></div>\n      <form',
)
rep('"질문 파일을 골라 주세요"', '"시험지를 골라 주세요"')
rep('"봇 설정 파일이 없어요"', '"봇 추가를 눌러 봇을 넣어 주세요"')
rep(
    '  <dialog class="ask" id="rAsk"',
    """  <dialog class="ask" id="bxAsk" aria-labelledby="bxT" aria-describedby="bxP">
    <h2 id="bxT">이 봇을 목록에서 뺄까요?</h2><ul><li id="bxN"></li></ul><p id="bxP"></p><p class="smsg bad" id="bxM" role="alert"></p>
    <div class="acts"><button type="button" class="btn" id="bxNo">취소</button><button type="button" class="btn" id="bxYes">빼기</button></div>
  </dialog>
  <dialog class="ask badd" id="bAdd" aria-labelledby="bAddT">
    <form class="form" id="bForm" novalidate><h2 id="bAddT">봇 추가</h2>
     <p>봇을 올리는 게 아니라 주소만 적어 둬요. 봇은 켜져 있어야 해요.</p>
     <label><span>이름 <i class="req">*</i></span><input name="name" required maxlength="60" autocomplete="off" placeholder="예: 보험 상담 봇"></label>
     <label><span>봇 주소 <i class="req">*</i></span><input class="mono" name="url" required maxlength="500" autocomplete="off" spellcheck="false" placeholder="http://localhost:8000/chat"></label>
     <label>버전<input name="version" maxlength="60" autocomplete="off" placeholder="비워 두면 v1"></label>
     <details class="conn"><summary>더 보기 <small>키가 필요하거나, 봇의 답을 못 읽을 때만 여세요</small></summary><div>
      <label>질문을 담을 칸 이름<input class="mono" name="question" maxlength="100" autocomplete="off" spellcheck="false" placeholder="비워 두면 message"><small>예: {"question": "얼마예요?"}로 받는 봇이면 question</small></label>
      <label>답이 담긴 칸 이름<input class="mono" name="answer" maxlength="100" autocomplete="off" spellcheck="false" placeholder="비워 두면 answer"><small>예: {"reply": "300원"}으로 답하는 봇이면 reply</small></label>
      <label class="wide">키 이름<input class="mono" name="key" maxlength="100" autocomplete="off" spellcheck="false" placeholder="예: MY_BOT_KEY"><small>키 값은 적지 마세요. 값은 .env에 두고, 여기엔 그 이름만 적어요</small></label></div></details>
     <div id="bRes" role="status"><p class="smsg bad" id="bMsg"></p><p class="mono" id="bDet"></p></div>
     <div class="acts"><button type="button" class="tbtn" id="bTry" title="봇에게 짧은 질문 하나를 보내 봐요">연결 확인</button><button type="button" class="btn" id="bNo">취소</button><button type="submit" class="btn" id="bOk">추가</button></div></form>
  </dialog>
  <dialog class="ask" id="rAsk\"""",
)
rep(
    'bs.innerHTML=S.bots.map((b,k)=>`<option value="${k}">${b.example?"예시 · ":""}${esc(b.file)} · ${esc(b.name)} ${esc(b.version)}</option>`).join("")||\'<option value="">봇 설정 없음</option>\';',
    "bs.innerHTML=botOpts();",
)
rep(
    'sel.innerHTML=S.bots.map((b,k)=>`<option value="${k}">${b.example?"예시 · ":""}${esc(b.name)} ${esc(b.version)}</option>`).join("")||\'<option value="">봇 설정 없음</option>\';',
    "sel.innerHTML=botOpts();",
)
rep(
    "function setupView(){",
    """/* 봇 목록: 이름과 버전만. 둘 다 같은 봇이 있을 때만 파일 이름을 붙여 구분한다 */
const botTxt=b=>(b.example?"예시 · ":"")+b.name+" · "+b.version;
function botOpts(){const B=DATA.setup.bots,t=B.map(botTxt);return t.map((x,k)=>`<option value="${k}">${esc(t.filter(y=>y===x).length>1?x+" ("+B[k].file+")":x)}</option>`).join("")||'<option value="">아직 봇이 없어요</option>'}
/* 봇 고르는 목록: 줄마다 x가 있어야 해서 직접 그린다. 고른 값은 숨긴 select(sBot)가 들고 있다. Delete 키로도 뺀다 */
function botBtn(){const s=$("sBot"),o=s.selectedOptions[0];$("sBotT").textContent=o?o.textContent:"아직 봇이 없어요";$("sBotB").disabled=!DATA.setup.bots.length}
{const s=$("sBot"),B=$("sBotB"),P=$("botPop"),A=$("bxAsk");let at=0,pick=null;const rows=()=>[...P.children],can=()=>!!(window.pywebview&&window.pywebview.api);
 const mark=i=>{const r=rows();at=Math.max(0,Math.min(r.length-1,i));r.forEach((x,k)=>x.classList.toggle("on",k===at));B.setAttribute("aria-activedescendant","bo"+at);r[at]?.scrollIntoView({block:"nearest"})};
 const shut=()=>{P.hidden=true;B.setAttribute("aria-expanded","false");B.removeAttribute("aria-activedescendant")};
 const open=()=>{P.innerHTML=[...s.options].map((o,k)=>`<div role="option" id="bo${k}" data-k="${k}" aria-selected="${k===s.selectedIndex}"><span>${esc(o.textContent)}</span>${can()?'<b class="bx" title="목록에서 빼기" aria-hidden="true">×</b>':""}</div>`).join("");P.hidden=false;B.setAttribute("aria-expanded","true");mark(s.selectedIndex)};
 const set=i=>{if(i===s.selectedIndex||!s.options[i])return;s.selectedIndex=i;for(const n of["input","change"])s.dispatchEvent(new Event(n,{bubbles:true}))};
 const ask=i=>{pick=DATA.setup.bots[i];if(!pick||!can())return;shut();$("bxN").textContent=s.options[i].textContent;$("bxP").textContent="지난 검사 결과는 그대로 남아요. "+(pick.mine?"설정 파일은 bots/.trash 폴더로 옮겨 둬요.":"MARKER에 들어 있는 봇이라 이 목록에서만 안 보이게 해요.");$("bxM").textContent="";A.showModal()};
 B.addEventListener("click",()=>P.hidden?open():shut());B.addEventListener("blur",shut);P.addEventListener("mousedown",e=>e.preventDefault());
 P.addEventListener("mousemove",e=>{const r=e.target.closest("[data-k]");if(r&&+r.dataset.k!==at)mark(+r.dataset.k)});
 P.addEventListener("click",e=>{const r=e.target.closest("[data-k]");if(!r)return;if(e.target.closest(".bx"))ask(+r.dataset.k);else{shut();set(+r.dataset.k)}});
 B.addEventListener("keydown",e=>{if(e.ctrlKey||e.metaKey)return;const n=s.options.length-1,go={ArrowDown:1,ArrowUp:-1,Home:-1e9,End:1e9}[e.key];
  if(P.hidden){if(go&&e.altKey){e.preventDefault();open()}else if(go){e.preventDefault();set(Math.max(0,Math.min(n,s.selectedIndex+go)))}return}
  if(go){e.preventDefault();mark(at+go)}else if(e.key==="Enter"||e.key===" "){e.preventDefault();shut();set(at)}else if(e.key==="Delete"){e.preventDefault();ask(at)}else if(e.key==="Escape"){e.preventDefault();e.stopPropagation();shut()}});
 $("bxNo").addEventListener("click",()=>A.close());
 $("bxYes").addEventListener("click",async()=>{if($("bxYes").disabled)return;$("bxYes").disabled=true;const now=pfBot(),gone=pick;
  try{const r=await window.pywebview.api.remove_bot(gone.full);if(!r.ok){$("bxM").textContent=r.error;return}delete PFD[gone.full];botSet(r.bots,now&&now.full);A.close();$("sBotM").textContent="목록에서 뺐어요: "+botTxt(gone)}
  catch(x){$("bxM").textContent="빼지 못했어요. 창을 다시 열어 주세요"}finally{$("bxYes").disabled=false}})}
/* 봇 추가: 새 봇을 고른 채로 두고, 직접 묻기에서 고른 봇은 그대로 둔다 */
function botSet(bots,full){const a=$("askBot"),was=DATA.setup.bots[+a.value],at=f=>Math.max(0,bots.findIndex(b=>b.full===f));DATA.setup.bots=bots;
 $("sBot").innerHTML=botOpts();$("sBot").value=String(at(full));if(a.options.length){a.innerHTML=botOpts();a.value=String(at(was?was.full:full))}pfFill();setupFill()}
{const D=$("bAdd"),F=$("bForm"),E=$("bMsg"),T=$("bTry"),can=()=>{$("bNew").disabled=!(window.pywebview&&window.pywebview.api)};can();addEventListener("pywebviewready",can);
 /* 연결 확인: 저장하지 않고 질문 하나만 보내 본다. 기다리는 사이 칸을 고치거나 창을 닫으면 그 결과는 버린다 */
 let turn=0;const say=(m,c,d)=>{E.className="smsg "+(c||"bad");E.textContent=m;$("bDet").textContent=d||""},fresh=()=>{turn++;say("");T.disabled=false;T.textContent="연결 확인"};
 F.addEventListener("input",fresh);D.addEventListener("close",fresh);
 T.addEventListener("click",async()=>{fresh();const me=turn;T.disabled=true;T.textContent="확인 중…";say("봇의 답을 기다리고 있어요","wait");let r;
  try{r=await window.pywebview.api.check_bot(Object.fromEntries(new FormData(F)))}catch(x){r={ok:false,error:"확인하지 못했어요. 창을 다시 열어 주세요"}}
  if(me!==turn)return;fresh();say(r.ok?r.message:r.error,r.ok?"ok":"bad",r.detail);
  const el=r.field&&F.elements[r.field];if(el){const d=el.closest("details");if(d)d.open=true;el.focus()}E.scrollIntoView({block:"nearest"})});
 $("bNew").addEventListener("click",()=>{F.reset();fresh();F.querySelector("details").open=false;D.showModal();F.elements.name.focus()});$("bNo").addEventListener("click",()=>D.close());
 F.addEventListener("submit",async e=>{e.preventDefault();if($("bOk").disabled)return;$("bOk").disabled=true;fresh();
  try{const r=await window.pywebview.api.add_bot(Object.fromEntries(new FormData(F)));if(!r.ok){say(r.error);return}
   D.close();botSet(r.bots,r.full);$("sBotM").textContent="봇을 추가했어요"}
  catch(x){say("추가하지 못했어요. 창을 다시 열어 주세요")}finally{$("bOk").disabled=false}});
 $("sBot").addEventListener("change",()=>{$("sBotM").textContent=""})}
function setupView(){""",
)
# 고른 봇은 번호가 아니라 파일로 넘긴다 (창을 연 뒤 봇 파일이 늘면 번호가 밀린다)
rep(
    'api.start_check({bot:$("sBot").value,',
    "api.start_check({full:(pfBot()||{}).full,",
)
rep(
    'ask_bot({bot:$("askBot").value,',
    'ask_bot({full:(DATA.setup.bots[+$("askBot").value]||{}).full,',
)
# 접혀 있는 응답 대기를 저장하지 못하면 펴서 까닭을 보인다
rep(
    "if(!await waitSave()){M.className",
    'if(!await waitSave()){$("conn").open=true;M.className',
)
rep(
    "</style>",
    """.req{font-style:normal;color:var(--red)}.botrow{display:flex;gap:8px}.botrow select{flex:1;min-width:0}.botrow .tbtn{flex:none;display:inline-flex;align-items:center}
.conn summary{cursor:pointer;font-size:12.5px;color:var(--mute);width:max-content;max-width:100%}.conn summary small{color:var(--dim);font-size:11.5px}.conn summary:focus-visible{outline:2px solid var(--lime);outline-offset:3px;border-radius:3px}.conn>div{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 18px;padding-top:12px}.conn .note{margin:0;overflow-wrap:anywhere}
.badd{width:min(520px,calc(100% - 48px));max-height:calc(100% - 48px);overflow:auto}.badd .form{margin:0;gap:14px;grid-template-columns:minmax(0,1fr)}.badd .form input{width:100%;box-sizing:border-box}.badd .acts{margin-top:4px}.badd .smsg{color:var(--red);margin:0}.badd .smsg.ok{color:var(--good)}.badd .smsg.wait{color:var(--mute)}#bDet{margin:6px 0 0;font-size:12px;overflow-wrap:anywhere}#bDet:empty{display:none}#bTry{margin-right:auto}.badd .smsg:empty{display:none}#bNo,#bxNo{background:none;border:1px solid var(--hair2);color:var(--ink)}#bxYes{background:var(--red);border-color:var(--red);color:#fff}:root:not([data-theme=light]) #bxYes{color:#111}#bxM:empty{display:none}
.botpick{position:relative;flex:1;min-width:0}#sBotB{all:unset;box-sizing:border-box;display:flex;align-items:center;width:100%;min-height:36px;padding:0 38px 0 13px;border:1px solid var(--hair);border-radius:6px;background:var(--bg2) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%239a9a95' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E") no-repeat right 14px center/14px;color:var(--ink);font-size:13.5px;cursor:default}#sBotB:is(:focus,[aria-expanded=true]){border-color:var(--lime);outline:1.5px solid var(--lime);outline-offset:-1px}#sBotB:disabled{color:var(--dim)}#sBotT{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#botPop{position:absolute;z-index:3;top:calc(100% + 4px);left:0;right:0;box-sizing:border-box;max-height:min(320px,50vh);overflow:auto;padding:4px;background:var(--bg);color:var(--ink);border:1px solid var(--hair2);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.18)}#botPop[hidden]{display:none}#botPop [data-k]{display:flex;align-items:center;gap:8px;padding:0 4px 0 11px;min-height:33px;border-radius:5px;font-size:13.5px;cursor:default;user-select:none}#botPop [data-k] span{flex:1;min-width:0;overflow-wrap:anywhere}#botPop [data-k].on{background:var(--bg2)}#botPop [aria-selected=true]{font-weight:600}#botPop [aria-selected=true] span::after{content:"✓";margin-left:8px;color:var(--good)}
.bx{flex:none;width:28px;height:28px;display:grid;place-items:center;border-radius:5px;font-size:17px;font-weight:400;line-height:1;color:var(--mute)}.bx:hover{color:var(--red);background:var(--hair)}
.cinfo{margin:0;display:grid;grid-template-columns:max-content minmax(0,1fr);gap:7px 18px;font-size:13px;line-height:1.6}.cinfo dt{color:var(--mute)}.cinfo dd{margin:0;color:var(--ink);overflow-wrap:anywhere}
</style>""",
)

# 연결 정보: 보기만 하는 값은 칸이 아니라 글자로. 최근에 쓴 봇을 위로 올린 목록은 검사 · 직접 묻기 뒤에 바로 받는다
rep(
    ' $("sBotF").textContent=b?b.path:"";$("sUrl").value=b?b.url:"";waitFill(b);\n $("sHead").value=b&&b.headers.length?b.headers.map(h=>h+": ***").join(" · "):"없음";',
    ' botBtn();$("sBotF").textContent=b?b.path:"";$("sUrl").textContent=b?b.url:"";waitFill(b);\n $("sHead").textContent=!b?"":!b.headers.length?"필요 없음":((b.keys||[]).join(", ")||"있음")+" (값은 안 보여요)";',
)
rep(
    ' LASTQ=$("sQ").value.trim(); RUNNING=true;',
    ' if(r.bots)botSet(r.bots,(pfBot()||{}).full);LASTQ=$("sQ").value.trim(); RUNNING=true;',
)
rep(
    "question:q});show(last)}",
    "question:q});if(last.bots)botSet(last.bots,(pfBot()||{}).full);show(last)}",
)
rep(
    "          <label>연결 방식<select disabled><option>주소로 연결 (REST API)</option></select></label>\n",
    "",
)
rep(
    '          <label class="wide">봇 주소<input class="mono" id="sUrl" readonly></label>\n',
    '          <dl class="cinfo wide"><dt>연결 방식</dt><dd>주소로 연결 (REST API)</dd><dt>봇 주소</dt><dd class="mono" id="sUrl"></dd><dt>봇 비밀번호 (키)</dt><dd id="sHead"></dd><dt>설정 파일</dt><dd class="mono" id="sBotF"></dd></dl></div></details>\n',
)
rep(
    '          <label class="wide"><span>인증 정보 (헤더) <small>(값은 안 보여요)</small></span><input class="mono" id="sHead" readonly></label>\n          <p class="note wide">설정 파일 <span class="mono" id="sBotF"></span></p></div></details>\n',
    "",
)
rep(
    "<small>봇 주소 · 응답 대기 · 인증 정보</small>",
    "<small>응답 대기 · 봇 주소 · 비밀번호</small>",
)

# 봇 설명서: 설명은 칸 안의 흐린 글로 옮기고, 제목 옆은 한 줄로 짧게
rep(
    "선택 · 봇에게는 안 보내고 봇 설정 파일에 적어 둬요",
    "비워도 돼요. MARKER만 보는 메모예요",
)
rep(
    'placeholder="예: 실손의료보험 약관 상담"',
    'placeholder="무엇을 알려 주는 봇인지 (예: 실손보험 약관 상담)"',
)
rep(
    'placeholder="예: 보험 용어를 잘 모르는 가입 고객"',
    'placeholder="누가 쓰는 봇인지 (예: 보험이 낯선 고객)"',
)

# 질문을 어디서: 내 시험지 · 문서로 만들기(고르는 화면까지, 만들기 단추는 준비 중)
rep(
    '<div class="fld wide"><label for="sQ">시험지',
    '<div class="qsrc wide" role="radiogroup" aria-label="질문을 어디서 가져올까요">\n           <label class="radio"><input type="radio" name="qsrc" value="mine" checked><span>내 시험지로 검사<small>질문과 정답이 적힌 파일을 골라요</small></span></label>\n           <label class="radio"><input type="radio" name="qsrc" value="docs"><span>문서로 질문 만들기<small>문서만 고르면 MARKER가 질문과 정답을 만들어요</small></span></label></div>\n          <div class="qdocs wide" id="qDocs" hidden>\n           <div class="fld"><label for="qdF">문서 <i class="req">*</i> <small id="qdN"></small></label><input id="qdF" type="search" autocomplete="off" placeholder="문서 이름으로 찾기"><div class="qdl" id="qdL"></div></div>\n           <div class="qdm"><p>고른 문서로 질문 30개를 만들어요. 검사하기 전에 12개를 먼저 보여 드리니, 이상한 질문은 고치거나 바꿀 수 있어요.</p><button type="button" class="btn" disabled>질문 만들기 (준비 중)</button></div></div>\n          <div class="fld wide qmine"><label for="sQ">시험지',
)
rep(
    '<label>질문 개수<input id="sLim"',
    '<label class="qmine">질문 개수<input id="sLim"',
)
rep(
    '<label class="ck wide"><input type="checkbox" id="sClar">',
    '<label class="ck wide qmine"><input type="checkbox" id="sClar">',
)
rep(
    '          <p class="note wide">문서에서 질문 자동 생성 · 저장한 세트는 준비 중이에요.</p>\n',
    "",
)
rep(
    "<small>비워도 돼요. MARKER만 보는 메모예요</small>",
    '<small id="pfH">비워도 돼요. MARKER만 보는 메모예요</small>',
)
rep(
    '<label>주제<input data-pf="topic"',
    '<label><span>주제 <i class="req dreq">*</i></span><input data-pf="topic"',
)
rep(
    '<label>대상<input data-pf="audience"',
    '<label><span>대상 <i class="req dreq">*</i></span><input data-pf="audience"',
)
rep(
    "/* 검사 시작 (#237)",
    '/* 질문을 어디서: 내 시험지(지금 되는 것) · 문서로 만들기(고르는 화면까지만. 만드는 기능은 아직 없다) */\nconst byDocs=()=>document.querySelector("[name=qsrc]:checked").value==="docs",QDP=new Set();\nfunction srcFill(){const d=byDocs();$("setf").classList.toggle("docs",d);$("qDocs").hidden=!d;$("pfH").textContent=d?"주제와 대상에 맞춰 질문을 만들어요":"비워도 돼요. MARKER만 보는 메모예요";if(d)docPick();setupFill()}\nfunction docPick(){const D=DATA.documents||[],q=$("qdF").value.normalize("NFC").trim().toLowerCase(),hit=D.filter(d=>d.name.normalize("NFC").toLowerCase().includes(q)),on=hit.filter(d=>QDP.has(d.path)),show=[...on,...hit.filter(d=>!QDP.has(d.path))].slice(0,Math.max(30,on.length));\n $("qdN").textContent=QDP.size?QDP.size+"개 골랐어요":"";$("qdL").innerHTML=show.map(d=>`<label title="${esc(d.path)}"><input type="checkbox" value="${esc(d.path)}"${QDP.has(d.path)?" checked":""}><span>${esc(d.name)}</span></label>`).join("")+(hit.length>show.length?`<p>${hit.length-show.length}개 더 있어요. 이름으로 찾아보세요</p>`:"")||`<p>${D.length?"맞는 문서가 없어요":"문서가 없어요. 문서 화면에서 먼저 넣어 주세요"}</p>`}\ndocument.querySelectorAll("[name=qsrc]").forEach(r=>r.addEventListener("change",srcFill));$("qdF").addEventListener("input",docPick);$("qdF").addEventListener("keydown",e=>{if(e.key==="Enter")e.preventDefault()});\n$("qdL").addEventListener("change",e=>{const v=e.target.value;e.target.checked?QDP.add(v):QDP.delete(v);$("qdN").textContent=QDP.size?QDP.size+"개 골랐어요":""});\n/* 검사 시작 (#237)',
)
rep(
    'M=$("sMsg");if(!api||RUNNING)return;',
    'M=$("sMsg");if(!api||RUNNING||byDocs())return;',
)
rep(
    "go.disabled=!api||!b||!q||L.bad||RUNNING;",
    'go.disabled=!api||!b||!q||L.bad||RUNNING||byDocs();if(byDocs())$("sCmd").textContent=$("sNote").textContent="";',
)
rep(
    '$("sWhy").textContent=RUNNING?"":',
    '$("sWhy").textContent=RUNNING?"":byDocs()?"문서로 질문 만들기는 준비 중이에요":',
)
rep(
    'location.hash="setup";route();$("sQ").value=s.path;setupFill()}',
    'location.hash="setup";route();document.querySelector("[name=qsrc][value=mine]").checked=true;$("sQ").value=s.path;srcFill()}',
)
rep(
    "</style>",
    ".qsrc,.qdocs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 18px}.qdocs[hidden],#setf.docs .qmine,#setf:not(.docs) .dreq{display:none}.form .qsrc .radio input{width:auto;height:auto;padding:0}.form .radio:has(input:focus-visible){outline:1.5px solid var(--lime);outline-offset:-1px}\n.qdl{max-height:190px;overflow:auto;border:1px solid var(--hair);border-radius:6px;padding:4px}.form .qdl label{display:flex;align-items:center;gap:9px;padding:5px 8px;border-radius:5px;font-size:13px;color:var(--ink);cursor:pointer}.qdl label:hover{background:var(--bg2)}.form .qdl input{flex:none;width:15px;height:15px;padding:0;margin:0;accent-color:var(--good)}.qdl span{min-width:0;overflow-wrap:anywhere}.qdl p{margin:0;padding:6px 8px;font-size:12px;color:var(--mute)}\n.qdm{display:flex;flex-direction:column;align-items:flex-start;gap:14px;padding-top:24px}.qdm p{margin:0;font-size:13px;line-height:1.7;color:var(--ink)}\n</style>",
)

# 봇 설명서: 제목 옆 글을 ? 설명으로 옮긴다
rep(
    '<small id="pfH">비워도 돼요. MARKER만 보는 메모예요</small>',
    '<div class="tipw" id="pfTip"><button type="button" class="qm" aria-label="봇 설명서가 뭐예요?" aria-describedby="pfTipT">?</button><div class="tip" role="tooltip" id="pfTipT">어떤 봇인지 적어 두면, 문서로 질문을 만들 때 이 봇에 더 맞는 질문이 나와요. (질문 만들기는 준비 중)<br><span id="pfH">비워도 돼요.</span> 적어도 봇은 바뀌지 않아요.</div></div>',
)
rep(
    '$("pfH").textContent=d?"주제와 대상에 맞춰 질문을 만들어요":"비워도 돼요. MARKER만 보는 메모예요";',
    '$("pfH").textContent=d?"주제와 대상은 꼭 적어 주세요.":"비워도 돼요.";',
)
rep(
    "/* 질문을 어디서: 내 시험지(지금",
    '/* ? 설명: 올리거나 누르거나 Tab으로 가면 보인다 (CSS). Esc로 닫고, 벗어났다 오면 다시 보인다 */\n{const w=$("pfTip"),b=w.querySelector("button"),off=x=>w.classList.toggle("off",x);b.addEventListener("click",()=>{off(false);b.focus()});for(const n of["mouseenter","focusin","focusout"])w.addEventListener(n,()=>off(false));b.addEventListener("keydown",e=>{if(e.key==="Escape"){e.stopPropagation();off(true)}})}\n/* 질문을 어디서: 내 시험지(지금',
)
rep(
    "</style>",
    ".tipw{position:relative;display:inline-flex}.qm{all:unset;box-sizing:border-box;width:20px;height:20px;display:grid;place-items:center;border:1px solid var(--hair2);border-radius:4px;font-size:12px;line-height:1;color:var(--mute);cursor:help}.qm:hover{color:var(--ink);border-color:var(--ink)}.qm:focus-visible{outline:2px solid var(--lime);outline-offset:2px}\n.tip{display:none;position:absolute;z-index:3;top:calc(100% + 6px);left:0;width:min(340px,60vw);box-sizing:border-box;padding:11px 14px;background:var(--bg);color:var(--ink);border:1px solid var(--hair2);border-radius:6px;box-shadow:0 8px 24px rgba(0,0,0,.18);font-size:13px;font-weight:400;line-height:1.65}.tipw:not(.off):is(:hover,:focus-within) .tip{display:block}.pfh .tip span{margin:0;font-size:inherit;color:inherit}\n</style>",
)

# 채점기 목록: 이름 옆에 무엇을 비교하는지
rep(
    '>${esc(j.label)}${j.name===S.defaultJudge?" (기본)":""}</option>',
    '>${esc(j.label)}${j.name===S.defaultJudge?" (기본)":""}${j.hint?" · "+esc(j.hint):""}</option>',
)
rep(
    "'<option disabled>문서 근거로 채점 (준비 중)</option>'",
    "'<option disabled>문서 근거로 채점 (준비 중) · 문서를 다시 읽고 확인</option>'",
)

# ? 도움말을 봇 설명서 · 채점기에 같은 모양으로. 질문 방식을 바꿔도 글과 자리가 그대로이게 두 화면을 겹쳐 둔다
rep(
    '<div class="tipw" id="pfTip"><button type="button" class="qm" aria-label="봇 설명서가 뭐예요?" aria-describedby="pfTipT">?</button><div class="tip" role="tooltip" id="pfTipT">어떤 봇인지 적어 두면, 문서로 질문을 만들 때 이 봇에 더 맞는 질문이 나와요. (질문 만들기는 준비 중)<br><span id="pfH">비워도 돼요.</span> 적어도 봇은 바뀌지 않아요.</div></div>',
    '<span class="tipw" id="pfTip"><button type="button" class="qm" aria-label="봇 설명서 도움말" aria-expanded="false" aria-describedby="pfTipT">?</button><span class="tip" role="tooltip" id="pfTipT"><b>적어 두면 뭐가 좋아요?</b><span>문서로 질문을 만들 때 이 봇에 더 맞는 질문이 나와요. (질문 만들기는 준비 중)</span><span>내 시험지로 검사할 때는 비워도 돼요. 적어도 봇은 바뀌지 않아요.</span></span></span>',
)
rep(
    '$("pfH").textContent=d?"주제와 대상은 꼭 적어 주세요.":"비워도 돼요.";',
    "",
)
rep(
    '<label>채점기<select id="sJudge"></select><small class="jnote" id="sJudgeH"></small></label>',
    '<div class="fld"><div class="lbt"><label for="sJudge">채점기</label><span class="tipw" id="jgTip"><button type="button" class="qm" aria-label="채점기 도움말" aria-expanded="false" aria-describedby="jgTipT">?</button><span class="tip" role="tooltip" id="jgTipT"><b>맞고 틀림을 누가 볼까요?</b><span><u>규칙 채점</u> 정답의 숫자와 글자가 봇 답에도 있는지 코드로 봐요. 무료예요.</span><span><u>AI 채점</u> 뜻이 같은지 AI가 읽고, 숫자는 코드로 한 번 더 봐요. OpenAI 키로 비용이 조금 들어요.</span><span><u>문서 근거로 채점</u> 문서를 다시 읽고 확인해요. 준비 중이라 지금은 시험지의 정답으로 채점해요.</span></span></span></div><select id="sJudge"></select></div>',
)
rep(
    '          <p class="note wide">문서 근거로 채점하는 기능은 준비 중이에요. 지금은 질문 파일의 정답 기준으로 채점해요.</p>\n',
    "",
)
rep(
    ' $("sJudgeH").textContent=judgeOf(j).note||"";\n',
    "",
)
rep(
    '<div class="qdocs wide" id="qDocs" hidden>',
    '<div class="qpan wide"><div class="qdocs" id="qDocs">',
)
rep(
    "질문 만들기 (준비 중)</button></div></div>\n",
    '질문 만들기 (준비 중)</button></div></div>\n          <div class="qmine" id="qMine">\n',
)
rep(
    '<div class="fld wide qmine"><label for="sQ">',
    '<div class="fld wide"><label for="sQ">',
)
rep(
    '<label class="qmine">질문 개수',
    "<label>질문 개수",
)
rep(
    '<label class="ck wide qmine"><input type="checkbox" id="sClar"><span><b>되묻기 켜기</b><small id="sClarH"></small></span></label>\n',
    '<label class="ck wide"><input type="checkbox" id="sClar"><span><b>되묻기 켜기</b><small id="sClarH"></small></span></label>\n          </div></div>\n',
)
rep(
    '$("qDocs").hidden=!d;',
    "",
)
rep(
    'if(byDocs())$("sCmd").textContent=$("sNote").textContent="";',
    "",
)
rep(
    ".qdocs[hidden],#setf.docs .qmine,#setf:not(.docs) .dreq{display:none}",
    "#setf:not(.docs) .dreq{display:none}.qpan{display:grid}.qpan>*{grid-area:1/1;min-width:0}.qmine{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px 18px;align-content:start}#setf.docs :is(.qmine,#sCmd,#sNote),#setf:not(.docs) .qdocs{visibility:hidden}@media(max-width:760px){.qmine,.qdocs,.qsrc{grid-template-columns:minmax(0,1fr)}}",
)
rep(
    ".qdl{max-height:190px;",
    ".qdl{height:150px;box-sizing:border-box;",
)
rep(
    ".qdm{display:flex;flex-direction:column;align-items:flex-start;gap:14px;padding-top:24px}",
    ".qdm{display:flex;flex-direction:column;align-items:flex-start;gap:14px;padding-top:24px}.qdocs{align-content:start}",
)
rep(
    '/* ? 설명: 올리거나 누르거나 Tab으로 가면 보인다 (CSS). Esc로 닫고, 벗어났다 오면 다시 보인다 */\n{const w=$("pfTip"),b=w.querySelector("button"),off=x=>w.classList.toggle("off",x);b.addEventListener("click",()=>{off(false);b.focus()});for(const n of["mouseenter","focusin","focusout"])w.addEventListener(n,()=>off(false));b.addEventListener("keydown",e=>{if(e.key==="Escape"){e.stopPropagation();off(true)}})}\n',
    '/* ? 도움말: 올리면 잠깐 뒤에, Tab으로 가면 바로 뜬다. 누르면 고정되고 다시 누르거나 바깥 · Esc로 닫는다. 아래 칸을 안 가리게 위에 띄우고, 자리가 없으면 아래에 */\n{const all=[];document.querySelectorAll(".tipw").forEach(w=>{const b=w.querySelector("button"),t=w.querySelector(".tip");let pin=false,tm=0;\n const hide=()=>{clearTimeout(tm);pin=false;w.classList.remove("on");b.setAttribute("aria-expanded","false")};\n const show=()=>{clearTimeout(tm);all.forEach(x=>x.w!==w&&x.hide());w.classList.add("on");w.classList.remove("below");w.classList.toggle("below",t.getBoundingClientRect().top<document.querySelector(".main").getBoundingClientRect().top+4);b.setAttribute("aria-expanded","true")};\n all.push({w,hide});w.addEventListener("mouseenter",()=>{clearTimeout(tm);tm=setTimeout(show,120)});w.addEventListener("mouseleave",()=>{clearTimeout(tm);if(!pin&&!b.matches(":focus-visible"))tm=setTimeout(hide,150)});\n b.addEventListener("focus",()=>{if(b.matches(":focus-visible"))show()});b.addEventListener("blur",()=>{if(!w.matches(":hover"))hide()});\n b.addEventListener("click",()=>{if(pin)hide();else{show();pin=true}})});\n const any=()=>all.find(x=>x.w.classList.contains("on"));\n addEventListener("keydown",e=>{const o=e.key==="Escape"&&any();if(o){e.stopPropagation();e.preventDefault();o.hide()}},true);\n addEventListener("pointerdown",e=>{const o=any();if(o&&!o.w.contains(e.target))o.hide()},true)}\n',
)
rep(
    ".tipw{position:relative;display:inline-flex}.qm{all:unset;box-sizing:border-box;width:20px;height:20px;display:grid;place-items:center;border:1px solid var(--hair2);border-radius:4px;font-size:12px;line-height:1;color:var(--mute);cursor:help}.qm:hover{color:var(--ink);border-color:var(--ink)}.qm:focus-visible{outline:2px solid var(--lime);outline-offset:2px}\n.tip{display:none;position:absolute;z-index:3;top:calc(100% + 6px);left:0;width:min(340px,60vw);box-sizing:border-box;padding:11px 14px;background:var(--bg);color:var(--ink);border:1px solid var(--hair2);border-radius:6px;box-shadow:0 8px 24px rgba(0,0,0,.18);font-size:13px;font-weight:400;line-height:1.65}.tipw:not(.off):is(:hover,:focus-within) .tip{display:block}.pfh .tip span{margin:0;font-size:inherit;color:inherit}\n",
    '.tipw{position:relative;display:inline-flex}.pfh .tipw{margin:0 0 0 -2px}.lbt{display:flex;align-items:center;gap:6px;min-height:18px}\n.qm{all:unset;position:relative;box-sizing:border-box;width:18px;height:18px;display:grid;place-items:center;border:1px solid var(--hair2);border-radius:5px;font-size:11.5px;font-weight:600;line-height:1;color:var(--mute);cursor:pointer;transition:background .12s,color .12s,border-color .12s}.qm::after{content:"";position:absolute;inset:-5px}.qm:hover,.tipw.on .qm{background:var(--ink);border-color:var(--ink);color:var(--bg)}.qm:focus-visible{outline:1.5px solid var(--lime);outline-offset:2px}\n.tip{display:none;position:absolute;z-index:4;bottom:calc(100% + 10px);left:-14px;width:min(318px,70vw);box-sizing:border-box;padding:13px 16px 14px;background:var(--bg);color:var(--ink);border:1px solid var(--hair2);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.18);text-align:left;white-space:normal;cursor:default;-webkit-user-select:text;user-select:text}.tipw.on .tip{display:grid;gap:7px;animation:tipin .12s ease-out}.tipw.below .tip{bottom:auto;top:calc(100% + 10px)}\n.tip::before{content:"";position:absolute;left:18px;bottom:-5.5px;width:9px;height:9px;background:var(--bg);border:solid var(--hair2);border-width:0 1px 1px 0;transform:rotate(45deg)}.tipw.below .tip::before{bottom:auto;top:-5.5px;border-width:1px 0 0 1px}.tip::after{content:"";position:absolute;left:0;right:0;top:100%;height:11px}.tipw.below .tip::after{top:auto;bottom:100%}\n.tipw .tip b{font-size:13px;font-weight:600;line-height:1.5;color:var(--ink)}.tipw .tip span{margin:0;font-size:12.5px;font-weight:400;line-height:1.6;color:var(--mute)}.tip u{display:block;text-decoration:none;font-weight:500;color:var(--ink)}@keyframes tipin{from{opacity:0;transform:translateY(3px)}}@media(prefers-reduced-motion:reduce){.tipw.on .tip{animation:none}}\n',
)

# .docs는 문서 목록 모양과 이름이 겹쳐 1px 밀렸다. 고른 채점기 칸에는 이름만 보인다
rep(
    'classList.toggle("docs",d)',
    'classList.toggle("bydoc",d)',
)
rep(
    "#setf:not(.docs) .dreq{display:none}",
    "#setf:not(.bydoc) .dreq{display:none}",
)
rep(
    "#setf.docs :is(.qmine,#sCmd,#sNote),#setf:not(.docs) .qdocs{visibility:hidden}",
    "#setf.bydoc :is(.qmine,#sCmd,#sNote),#setf:not(.bydoc) .qdocs{visibility:hidden}#setf.bydoc :is(#sCmd,#sNote){overflow:hidden}selectedcontent small{display:none}selectedcontent{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#sJudge option small{font-size:12px;color:inherit;opacity:.8}",
)
rep(
    '$("sJudge").innerHTML=S.judges.filter',
    '$("sJudge").innerHTML="<button><selectedcontent></selectedcontent></button>"+S.judges.filter',
)
rep(
    '${j.hint?" · "+esc(j.hint):""}</option>',
    '${j.hint?`<small> · ${esc(j.hint)}</small>`:""}</option>',
)
rep(
    "문서 근거로 채점 (준비 중) · 문서를 다시 읽고 확인</option>",
    "문서 근거로 채점 (준비 중)<small> · 문서를 다시 읽고 확인</small></option>",
)
rep(
    'const d=byDocs();$("setf").classList.toggle("bydoc",d)',
    'const d=byDocs();["sNote","sCmd"].forEach(i=>{const e=$(i);e.style.height=d?getComputedStyle(e).height:""});$("setf").classList.toggle("bydoc",d)',
)

# 비교 화면의 ?도 같은 모양 · 같은 동작으로. .tip 이름이 겹쳐 비교 말풍선이 깨져서 새 모양은 .tipw 안에만 건다
rep(
    '<span class="tq"><button type="button" aria-label="이 화면 설명" aria-expanded="false" aria-controls="tCmp">?</button><span class="tip" id="tCmp">\n       <span class="tl"><b>비교하는 법</b>같은 시험지로 돌린 결과 두 개를 골라요. 봇이나 채점기 중 하나만 바꿔야 공정해요.</span>\n       <span class="tl"><b>질문마다 보기</b>질문을 누르면 이전 답과 이후 답이 나란히 나와요. 나빠진 질문이 맨 위에 있고, 위아래 화살표 키로도 넘겨요.</span>\n       <span class="tl" id="tSave"><b>파일로 저장</b>받는 사람은 MARKER 없이 브라우저로 열 수 있어요. 질문과 문서 내용이 그대로 들어가니 회사 밖으로 보낼 때는 조심해 주세요.</span></span></span>',
    '<span class="tipw" id="cmpTip"><button type="button" class="qm" aria-label="비교 도움말" aria-expanded="false" aria-describedby="tCmp">?</button><span class="tip" role="tooltip" id="tCmp"><b>비교는 어떻게 해요?</b><span><u>두 검사 고르기</u> 같은 시험지로 돌린 결과 두 개를 골라요. 봇이나 채점기 중 하나만 바꿔야 공정해요.</span><span><u>질문마다 보기</u> 질문을 누르면 이전 답과 이후 답이 나란히 나와요. 나빠진 질문이 맨 위에 있고, 위아래 화살표 키로도 넘겨요.</span><span id="tSave"><u>파일로 저장</u> 받는 사람은 MARKER 없이 브라우저로 열 수 있어요. 질문과 문서 내용이 그대로 들어가니 회사 밖으로 보낼 때는 조심해 주세요.</span></span></span>',
)
rep(
    ".tq{position:relative;z-index:30}\n.tq>button{all:unset;box-sizing:border-box;cursor:pointer;width:18px;height:18px;display:grid;place-items:center;border:1px solid var(--dim);border-radius:2px;font:600 11px/1 var(--ff);color:var(--mute)}\n.tq>button:hover,.tq>button:focus-visible{background:var(--ink);border-color:var(--ink);color:var(--bg)}.tq>button:focus-visible{outline:2px solid var(--ink);outline-offset:2px}\n.tq>.tip{position:absolute;top:100%;left:0;margin:8px 0 0;width:320px;padding:12px 14px;background:var(--ink);color:var(--bg);border-radius:2px;font:400 12.5px/1.55 var(--ff);word-break:keep-all;display:none}\n.tq.on>.tip{display:block}.tq.on>button{background:var(--ink);border-color:var(--ink);color:var(--bg)}.tl{display:block}.tl+.tl{margin-top:9px}.tl b{display:block;font-weight:600}",
    "",
)
rep(
    '/* 네모 "?" 설명: 누르면 열리고, 다시 누르거나 바깥을 누르거나 Esc면 닫힌다 */\n{const tq=(q,on)=>{q.classList.toggle("on",on);q.querySelector("button").setAttribute("aria-expanded",on)},shut=x=>document.querySelectorAll(".tq.on").forEach(q=>q!==x&&tq(q,false));\ndocument.addEventListener("click",e=>{const q=e.target.closest(".tq");shut(q);if(q&&e.target.closest("button"))tq(q,!q.classList.contains("on"))});\ndocument.addEventListener("keydown",e=>{if(e.key==="Escape")shut()});addEventListener("hashchange",()=>shut())}\n',
    "",
)
rep(
    '.tip{display:none;position:absolute;z-index:4;bottom:calc(100% + 10px);left:-14px;width:min(318px,70vw);box-sizing:border-box;padding:13px 16px 14px;background:var(--bg);color:var(--ink);border:1px solid var(--hair2);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.18);text-align:left;white-space:normal;cursor:default;-webkit-user-select:text;user-select:text}.tipw.on .tip{display:grid;gap:7px;animation:tipin .12s ease-out}.tipw.below .tip{bottom:auto;top:calc(100% + 10px)}\n.tip::before{content:"";position:absolute;left:18px;bottom:-5.5px;width:9px;height:9px;background:var(--bg);border:solid var(--hair2);border-width:0 1px 1px 0;transform:rotate(45deg)}.tipw.below .tip::before{bottom:auto;top:-5.5px;border-width:1px 0 0 1px}.tip::after{content:"";position:absolute;left:0;right:0;top:100%;height:11px}.tipw.below .tip::after{top:auto;bottom:100%}\n.tipw .tip b{font-size:13px;font-weight:600;line-height:1.5;color:var(--ink)}.tipw .tip span{margin:0;font-size:12.5px;font-weight:400;line-height:1.6;color:var(--mute)}.tip u{display:block;text-decoration:none;font-weight:500;color:var(--ink)}',
    '.tipw>.tip{display:none;position:absolute;z-index:4;bottom:calc(100% + 10px);left:-14px;width:min(318px,70vw);box-sizing:border-box;padding:13px 16px 14px;background:var(--bg);color:var(--ink);border:1px solid var(--hair2);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.18);text-align:left;white-space:normal;cursor:default;-webkit-user-select:text;user-select:text}.tipw.on>.tip{display:grid;gap:7px;animation:tipin .12s ease-out}.tipw.below>.tip{bottom:auto;top:calc(100% + 10px)}\n.tipw>.tip::before{content:"";position:absolute;left:18px;bottom:-5.5px;width:9px;height:9px;background:var(--bg);border:solid var(--hair2);border-width:0 1px 1px 0;transform:rotate(45deg)}.tipw.below>.tip::before{bottom:auto;top:-5.5px;border-width:1px 0 0 1px}.tipw>.tip::after{content:"";position:absolute;left:0;right:0;top:100%;height:11px}.tipw.below>.tip::after{top:auto;bottom:100%}\n.tipw>.tip b{font-size:13px;font-weight:600;line-height:1.5;color:var(--ink)}.tipw>.tip span{margin:0;font-size:12.5px;font-weight:400;line-height:1.6;color:var(--mute)}.tipw>.tip u{display:block;text-decoration:none;font-weight:500;color:var(--ink)}',
)
rep(
    ".tipw{position:relative;display:inline-flex}",
    ".tipw{position:relative;display:inline-flex}.tipw.on{z-index:30}",
)
rep(
    ".tipw.on .tip{animation:none}",
    ".tipw.on>.tip{animation:none}",
)
rep(
    "if(o&&!o.w.contains(e.target))o.hide()},true)}",
    'if(o&&!o.w.contains(e.target))o.hide()},true);addEventListener("hashchange",()=>all.forEach(x=>x.hide()))}',
)

# ?는 칸 이름이 아니라 제목 옆에 둔다
rep(
    '<div class="fld"><div class="lbt"><label for="sJudge">채점기</label><span class="tipw" id="jgTip"><button type="button" class="qm" aria-label="채점기 도움말" aria-expanded="false" aria-describedby="jgTipT">?</button><span class="tip" role="tooltip" id="jgTipT"><b>맞고 틀림을 누가 볼까요?</b><span><u>규칙 채점</u> 정답의 숫자와 글자가 봇 답에도 있는지 코드로 봐요. 무료예요.</span><span><u>AI 채점</u> 뜻이 같은지 AI가 읽고, 숫자는 코드로 한 번 더 봐요. OpenAI 키로 비용이 조금 들어요.</span><span><u>문서 근거로 채점</u> 문서를 다시 읽고 확인해요. 준비 중이라 지금은 시험지의 정답으로 채점해요.</span></span></span></div><select id="sJudge"></select></div>',
    '<label>채점기<select id="sJudge"></select></label>',
)
rep(
    "<legend><span>채점</span></legend>",
    '<legend class="lgt"><span>채점</span><span class="tipw" id="jgTip"><button type="button" class="qm" aria-label="채점 도움말" aria-expanded="false" aria-describedby="jgTipT">?</button><span class="tip" role="tooltip" id="jgTipT"><b>맞고 틀림을 누가 볼까요?</b><span><u>규칙 채점</u> 정답의 숫자와 글자가 봇 답에도 있는지 코드로 봐요. 무료예요.</span><span><u>AI 채점</u> 뜻이 같은지 AI가 읽고, 숫자는 코드로 한 번 더 봐요. OpenAI 키로 비용이 조금 들어요.</span><span><u>문서 근거로 채점</u> 문서를 다시 읽고 확인해요. 준비 중이라 지금은 시험지의 정답으로 채점해요.</span></span></span></legend>',
)
rep(
    ".pfh .tipw{margin:0 0 0 -2px}.lbt{display:flex;align-items:center;gap:6px;min-height:18px}",
    ".pfh .tipw{margin:0 0 0 -2px}.form legend.lgt{justify-content:flex-start;align-items:center;gap:8px}",
)
rep(
    ".cmpT{display:flex;align-items:center;gap:10px}",
    ".cmpT{display:flex;align-items:center;gap:8px}",
)

# 실시간 머리말: 채점기 번호 대신 이름, 끝나면 결과 화면과 같은 시간
rep(
    '채점 ${esc(m.judge||"")}${cost?',
    '${m.judge?judgeTag(m.judge):""}${cost?',
)
rep(
    "dur(Math.floor(st.elapsed))",
    "dur(run?Math.floor(st.elapsed):st.elapsed)",
)

# 실시간은 한 질문에 한 줄 · 최근 50개, 새 검사에는 고른 시험지 미리보기
rep(
    'function feedRow(x){const k=fkind(x),li=(l,c,t,parts)=>t?`<p class="${c}"><span class="fl">${l}</span>${mkText(parts,t)}</p>`:"";\n return`<span class="id">${esc(String(x.id))}</span><div><p>${esc(x.question||"")}</p>${li("봇 답","a",x.error?"(봇 오류) "+x.error:x.answer||"(빈 답)",x.error?null:x.answerMarks)}${k==="bad"||k==="part"?li("정답","g",x.gold||(x.type==="trap"?"문서에 없음. 없다고 답해야 함.":""),x.goldMarks):""}${li("이유","y",x.reason)}${x.dialogue?`<p class="tk">${talkN(x)} · 대화 보기 ▾</p>${talkHTML(x)}`:""}</div><div>${FKT[k]?`<span class="wait">${FKT[k]}</span>`:vtag(x.verdict)}${took(x)?`<span class="tm">${took(x)}</span>`:""}</div>`}\n',
    '/* 한 질문에 한 줄. 틀린 답만 "봇 답 → 정답"을 짧게 붙인다. 이유 · 긴 답 · 시간은 결과 화면에서 */\nconst LMAX=50,LST={good:"정답",part:"부분",bad:"오답"},lcut=(parts,t)=>{const m=(parts||[]).filter(p=>p[1]);return m.length?m.map(p=>mkText([p],"")).join(" "):esc(t)};\nfunction feedRow(x){const k=fkind(x),d=k==="err"?esc(x.error||""):k==="bad"||k==="part"?`<span class="la">${lcut(x.answerMarks,x.answer||"(빈 답)")}</span><i aria-hidden="true">→</i><span class="lg">정답 ${x.gold?mkText(x.goldMarks,x.gold):x.type==="trap"?"문서에 없음":"–"}</span>`:"";\n return`<b class="ls">${LST[k]||FKT[k]}</b><span class="lq">${esc(x.question||String(x.id))}</span>${d?`<span class="ld">${d}</span>`:""}`}\n',
)
rep(
    ' its.forEach((x,i)=>{const k=fkind(x),key=k+"|"+x.verdict;if(FEED.key[i]===key||(k==="wait"&&FEED.key[i]))return;FEED.key[i]=key;\n  let el=F.querySelector(`[data-i="${i}"]`);if(!el){el=document.createElement("div");el.dataset.i=i;F.append(el)}\n  el.className="fi "+k+(el.classList.contains("open")?" open":"");el.dataset.k=k;el.innerHTML=feedRow(x)});',
    ' const rows=its.map((x,i)=>[x,i,fkind(x)]).filter(r=>FEED.filter==="all"||r[2]===FEED.filter),show=rows.slice(-LMAX),keep=new Set(show.map(r=>String(r[1])));\n F.querySelectorAll("[data-i]").forEach(el=>{if(!keep.has(el.dataset.i))el.remove()});\n let at=F.querySelector("[data-i]");show.forEach(([x,i,k])=>{const key=k+"|"+x.verdict;let el=at&&at.dataset.i===String(i)?at:null;\n  if(el)at=el.nextElementSibling;else{el=document.createElement("div");el.dataset.i=i;F.insertBefore(el,at)}\n  if(el.dataset.key===key)return;el.dataset.key=key;el.dataset.k=k;el.className="lr "+k;el.title=x.question||"";el.innerHTML=feedRow(x)});\n $("lvMore").hidden=rows.length<=LMAX;$("lvMore").textContent=`최근 ${LMAX}개만 보여요. 앞의 ${rows.length-LMAX}개는 검사가 끝나면 결과에서 볼 수 있어요.`;',
)
rep(
    ' let vis=0;F.querySelectorAll("[data-i]").forEach(el=>{el.hidden=FEED.filter!=="all"&&el.dataset.k!==FEED.filter;if(!el.hidden)vis++});\n',
    " const vis=show.length;\n",
)
rep(
    "FEED.key=[];",
    "",
)
rep(
    'F.insertAdjacentHTML("beforeend",`<div class="fi now"><span class="id">${esc(String(now.id??""))}</span><div><p>${esc(now.question)}</p></div><div><span class="wait">봇에 묻는 중…${st.currentSeconds!=null?" "+dur(Math.floor(st.currentSeconds)):""}</span></div></div>`)',
    'F.insertAdjacentHTML("beforeend",`<div class="lr now"><b class="ls">묻는 중…</b><span class="lq">${esc(now.question)}</span><span class="ld">${st.currentSeconds!=null?dur(Math.floor(st.currentSeconds)):""}</span></div>`)',
)
rep(
    "여기에 질문 · 봇 답 · 판정이 한 줄씩 나와요.",
    "여기에 질문과 판정이 한 줄씩 나와요.",
)
rep(
    '$("feed").addEventListener("click",e=>{const r=e.target.closest("[data-i]");if(r&&!dragged(e))r.classList.toggle("open")});\n',
    "",
)
rep(
    '      <div class="feed" id="feed"',
    '      <p class="lvmore" id="lvMore" hidden></p>\n      <div class="feed" id="feed"',
)
rep(
    '.fi{display:grid;grid-template-columns:88px minmax(0,1fr) 168px;gap:14px;padding:13px 10px;border-bottom:1px solid var(--hair);cursor:pointer}.fi:hover{background:var(--bg2)}\n.fi.bad{box-shadow:inset 2px 0 0 var(--red)}.fi.part{box-shadow:inset 2px 0 0 var(--amber)}\n.fi .id{font:12px/1.7 "JetBrains Mono",var(--ff),monospace;color:var(--mute)}.fi p{margin:0;line-height:1.55;overflow-wrap:anywhere}.fi p+p{margin-top:3px}\n.fi .fl{display:inline-block;width:44px;color:var(--dim);font-size:12px}.fi .a,.fi .g,.fi .y{color:var(--mute);font-size:13.5px}\n.fi:not(.open) .a,.fi:not(.open) .g{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}.fi:not(.open) .y{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.fi .wait{font-size:12.5px;color:var(--mute)}.fi.now{cursor:default}.fi.now .wait::before{content:"";display:inline-block;width:7px;height:7px;margin-right:7px;border-radius:50%;background:var(--good);animation:pulse 1.6s infinite}\n@media(prefers-reduced-motion:reduce){.fi.now .wait::before{animation:none}}\n',
    ".lr{display:flex;align-items:baseline;gap:16px;padding:11px 12px;border-bottom:1px solid var(--hair);font-size:15px;line-height:1.5;white-space:nowrap}.lr>span{min-width:0;overflow:hidden;text-overflow:ellipsis}\n.lr .ls{flex:none;min-width:64px;font-size:13px;font-weight:600;color:var(--mute)}.lr.good .ls{color:var(--good)}.lr.bad .ls,.lr.err .ls{color:var(--red)}.lr.part .ls{color:var(--amber)}.lr.bad,.lr.err{box-shadow:inset 2px 0 0 var(--red)}.lr.part{box-shadow:inset 2px 0 0 var(--amber)}\n.lr .lq{flex:1 1 0;color:var(--ink)}.lr .ld{flex:0 1 auto;max-width:52%;display:flex;gap:8px;font-size:13.5px;color:var(--mute)}.lr .ld>span{min-width:0;overflow:hidden;text-overflow:ellipsis}.lr .ld>i{flex:none;font-style:normal}.lr.now .lq{color:var(--mute)}.lr.now .ls{color:var(--good)}\n.lvmore{margin:12px 0 0;font-size:12.5px;color:var(--mute)}\n",
)
rep(
    '<small class="bad" id="sQh" role="status"></small></div>',
    '<small class="bad" id="sQh" role="status"></small><div class="qpv" id="qPv" hidden></div></div>',
)
rep(
    " const qs=(DATA.questionSets||[]).find(x=>x.path===q);\n",
    " const qs=(DATA.questionSets||[]).find(x=>x.path===q);qPrev(q,qs);\n",
)
rep(
    "function setupFill(){",
    '/* 고른 시험지 미리보기: 앞의 3개 질문과 정답. data/ 밖에서 고른 파일은 고를 때 받은 줄로 보여 준다 */\nfunction qPrev(q,s){const E=$("qPv"),rows=((s&&s.rows)||PICKR[q]||[]).slice(0,3),key=rows.length?q+"|"+(s?s.n:PICKN[q]):"";if(E.dataset.key===key)return;E.dataset.key=key;E.hidden=!rows.length;\n E.innerHTML=!rows.length?"":`<div class="qpt"><b>질문 ${s?s.n:PICKN[q]}개</b>${s?\'<button type="button" class="lnk" id="qPvAll">시험지 전체 보기 →</button>\':""}</div><ol>${rows.map(r=>{const g=r.gold||(r.type==="trap"?"문서에 없음":"정답 없음");return`<li><span title="${esc(r.text||"")}">${esc(r.text||"")}</span><i aria-hidden="true">→</i><span title="${esc(g)}">${esc(g)}</span></li>`}).join("")}</ol>`}\nfunction setupFill(){',
)
rep(
    "const PICKN={};",
    'const PICKN={},PICKR={};$("qPv").addEventListener("click",e=>{if(e.target.closest("#qPvAll"))openQS($("sQ").value.trim())});',
)
rep(
    "PICKN[r.path]=r.n;",
    "PICKN[r.path]=r.n;PICKR[r.path]=r.rows;",
)
rep(
    " window.drawQS=()=>{const S=QS();\n",
    ' window.openQS=p=>{const k=QS().findIndex(x=>x.path===p);if(k>=0){cs=k;qf="all"}location.hash="questions"};\n window.drawQS=()=>{const S=QS();\n',
)
rep(
    "selectedcontent small{display:none}",
    ".form .qpv{margin-top:8px;padding:11px 14px 12px;border:1px solid var(--hair);border-radius:6px;font-size:13px}.qpt{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:6px}.qpt b{font-weight:600;color:var(--ink)}.qpt .lnk{font-size:12.5px}.qpv ol{margin:0;padding:0 0 0 18px;color:var(--mute)}.qpv li{line-height:1.75}.qpv li::marker{font-size:12px}.qpv li>*{display:inline-block;vertical-align:bottom;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.qpv li>span:first-child{max-width:62%;color:var(--ink)}.qpv li>i{margin:0 8px;font-style:normal}.qpv li>span:last-child{max-width:calc(38% - 34px)}selectedcontent small{display:none}",
)

# 긴 질문 · 긴 답: 미리보기는 두 칸에 두 줄까지, 실시간은 칸을 맞춰 한 줄로
rep(
    ".qpv ol{margin:0;padding:0 0 0 18px;color:var(--mute)}.qpv li{line-height:1.75}.qpv li::marker{font-size:12px}.qpv li>*{display:inline-block;vertical-align:bottom;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.qpv li>span:first-child{max-width:62%;color:var(--ink)}.qpv li>i{margin:0 8px;font-style:normal}.qpv li>span:last-child{max-width:calc(38% - 34px)}",
    ".qpv ol{display:grid;grid-template-columns:auto minmax(0,1.5fr) minmax(0,1fr);margin:0;padding:0;list-style:none;counter-reset:q}.qpv li{display:grid;grid-template-columns:subgrid;grid-column:1/-1;column-gap:14px;padding:7px 0;border-top:1px solid var(--hair);line-height:1.5;color:var(--mute);counter-increment:q}.qpv li::before{content:counter(q);color:var(--dim);font-variant-numeric:tabular-nums}.qpv li>span{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;overflow-wrap:anywhere;align-self:start}.qpv li>.pq{color:var(--ink)}",
)
rep(
    'return`<li><span title="${esc(r.text||"")}">${esc(r.text||"")}</span><i aria-hidden="true">→</i><span title="${esc(g)}">${esc(g)}</span></li>`',
    'return`<li><span class="pq" title="${esc(r.text||"")}">${esc(r.text||"")}</span><span class="pg" title="${esc(g)}">${esc(g)}</span></li>`',
)
rep(
    ".lr{display:flex;align-items:baseline;gap:16px;padding:11px 12px;border-bottom:1px solid var(--hair);font-size:15px;line-height:1.5;white-space:nowrap}.lr>span{min-width:0;overflow:hidden;text-overflow:ellipsis}\n",
    ".lr{display:grid;grid-template-columns:64px minmax(0,1.2fr) minmax(0,1fr);align-items:baseline;gap:4px 16px;padding:11px 12px;border-bottom:1px solid var(--hair);font-size:15px;line-height:1.5}.lr span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}\n",
)
rep(
    ".lr .lq{flex:1 1 0;color:var(--ink)}.lr .ld{flex:0 1 auto;max-width:52%;display:flex;gap:8px;font-size:13.5px;color:var(--mute)}.lr .ld>span{min-width:0;overflow:hidden;text-overflow:ellipsis}.lr .ld>i{flex:none;font-style:normal}.lr.now .lq{color:var(--mute)}.lr.now .ls{color:var(--good)}",
    ".lr .lq{color:var(--ink)}.lr .lq:last-child{grid-column:2/-1}.lr .ld{font-size:13.5px;color:var(--mute)}.lr:is(.bad,.part) .ld{display:grid;grid-template-columns:minmax(0,max-content) auto minmax(0,max-content);gap:8px}.lr .ld>i{font-style:normal}.lr.now .ld{text-align:right}.lr.now .lq{color:var(--mute)}.lr.now .ls{color:var(--good)}@media(max-width:1000px){.lr:is(.bad,.part,.err){grid-template-columns:64px minmax(0,1fr)}.lr:is(.bad,.part,.err) .ld{grid-column:2}.lr.now{grid-template-columns:64px minmax(0,1fr) auto}}",
)
rep(
    '`<span class="la">${',
    '`<span class="la" title="${esc(x.answer||"")}">${',
)
rep(
    '<span class="lg">정답 ',
    '<span class="lg" title="${esc(x.gold||"")}">정답 ',
)

# 시험지도 봇처럼 목록에서 고르고, "시험지 추가"로 넣는다
rep(
    '<span class="pg" title="${esc(g)}">',
    '<span class="pa" title="${esc(g)}">',
)
rep(
    "gap:8px}.lr .ld>i{",
    "gap:8px;justify-content:start}.lr .ld>i{",
)
rep(
    ".botpick{position:relative;flex:1;min-width:0}#sBotB{all:unset;box-sizing:border-box;display:flex;align-items:center;width:100%;min-height:36px;padding:0 38px 0 13px;border:1px solid var(--hair);border-radius:6px;background:var(--bg2) url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%239a9a95' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\") no-repeat right 14px center/14px;color:var(--ink);font-size:13.5px;cursor:default}#sBotB:is(:focus,[aria-expanded=true]){border-color:var(--lime);outline:1.5px solid var(--lime);outline-offset:-1px}#sBotB:disabled{color:var(--dim)}#sBotT{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}",
    ".botpick{position:relative;flex:1;min-width:0}.pickb{all:unset;box-sizing:border-box;display:flex;align-items:center;width:100%;min-height:36px;padding:0 38px 0 13px;border:1px solid var(--hair);border-radius:6px;background:var(--bg2) url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%239a9a95' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\") no-repeat right 14px center/14px;color:var(--ink);font-size:13.5px;cursor:default}.pickb:is(:focus,[aria-expanded=true]){border-color:var(--lime);outline:1.5px solid var(--lime);outline-offset:-1px}.pickb:disabled{color:var(--dim)}.pickb>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}",
)
rep(
    '#botPop{position:absolute;z-index:3;top:calc(100% + 4px);left:0;right:0;box-sizing:border-box;max-height:min(320px,50vh);overflow:auto;padding:4px;background:var(--bg);color:var(--ink);border:1px solid var(--hair2);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.18)}#botPop[hidden]{display:none}#botPop [data-k]{display:flex;align-items:center;gap:8px;padding:0 4px 0 11px;min-height:33px;border-radius:5px;font-size:13.5px;cursor:default;user-select:none}#botPop [data-k] span{flex:1;min-width:0;overflow-wrap:anywhere}#botPop [data-k].on{background:var(--bg2)}#botPop [aria-selected=true]{font-weight:600}#botPop [aria-selected=true] span::after{content:"✓";margin-left:8px;color:var(--good)}',
    '.pickp{position:absolute;z-index:3;top:calc(100% + 4px);left:0;right:0;box-sizing:border-box;max-height:min(320px,50vh);overflow:auto;padding:4px;background:var(--bg);color:var(--ink);border:1px solid var(--hair2);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.18)}.pickp[hidden]{display:none}.pickp [data-k]{display:flex;align-items:center;gap:8px;padding:0 4px 0 11px;min-height:33px;border-radius:5px;font-size:13.5px;cursor:default;user-select:none}.pickp [data-k] span{flex:1;min-width:0;overflow-wrap:anywhere}.pickp [data-k].on{background:var(--bg2)}.pickp [aria-selected=true]{font-weight:600}.pickp [aria-selected=true] span::after{content:"✓";margin-left:8px;color:var(--good)}',
)
rep(
    '<div class="botpick" id="botPick"><select',
    '<div class="botpick"><select',
)
rep(
    '<button type="button" id="sBotB" role',
    '<button type="button" class="pickb" id="sBotB" role',
)
rep(
    '<div id="botPop" role',
    '<div class="pickp" id="botPop" role',
)
rep(
    '<div class="qbox"><input class="mono" id="sQ" aria-required="true" spellcheck="false" autocomplete="off" aria-describedby="sQh"><span class="qg mono" id="sQg" aria-hidden="true"></span><button type="button" class="qdir" id="sPick" title="파일 찾기" aria-label="파일 찾기"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg></button></div><small class="bad" id="sQh" role="status"></small>',
    '<div class="botrow"><div class="botpick"><input type="hidden" id="sQ"><button type="button" class="pickb" id="sQB" role="combobox" aria-haspopup="listbox" aria-controls="qPop" aria-expanded="false" aria-required="true" aria-labelledby="sQL sQT"><span id="sQT"></span></button><div class="pickp" id="qPop" role="listbox" aria-labelledby="sQL" hidden></div></div><button type="button" class="tbtn" id="qNew">시험지 추가</button></div><div class="qmsg" id="sQh" role="status"></div>',
)
rep(
    '<label for="sQ">시험지',
    '<label for="sQB" id="sQL">시험지',
)
rep(
    ".qpt{display:flex",
    ".qmsg{font-size:12.5px;line-height:1.6;color:var(--good)}.qmsg.bad{color:var(--red)}.qmsg:empty{display:none}.qmsg b{display:block;font-weight:600}.qmsg span{display:block;color:var(--ink)}.qpt{display:flex",
)
rep(
    '.qbox{position:relative;display:grid}.form .qbox input{padding-right:46px;width:100%;box-sizing:border-box}\n.qg{position:absolute;left:15px;right:46px;top:0;height:36px;display:flex;align-items:center;overflow:hidden;white-space:pre;pointer-events:none;font-size:12.5px;color:var(--dim)}.qg i{font-style:normal;visibility:hidden}\n.qg kbd{font:11px "JetBrains Mono",var(--ff),monospace;margin-left:10px;padding:1px 6px;border:1px solid var(--hair2);border-radius:4px;color:var(--mute)}\n',
    "",
)
rep(
    ".qdir{all:unset;box-sizing:border-box;position:absolute;right:1px;top:1px;width:38px;height:34px;display:grid;place-items:center;border-left:1px solid var(--hair);border-radius:0 6px 6px 0;color:var(--mute);cursor:pointer}.qdir:hover{color:var(--ink);background:var(--bg3)}.qdir:focus-visible{outline:2px solid var(--lime)}",
    "",
)
rep(
    '{const s=$("sBot"),B=$("sBotB"),P=$("botPop"),A=$("bxAsk");let at=0,pick=null;const rows=()=>[...P.children],can=()=>!!(window.pywebview&&window.pywebview.api);\n const mark=i=>{const r=rows();at=Math.max(0,Math.min(r.length-1,i));r.forEach((x,k)=>x.classList.toggle("on",k===at));B.setAttribute("aria-activedescendant","bo"+at);r[at]?.scrollIntoView({block:"nearest"})};\n const shut=()=>{P.hidden=true;B.setAttribute("aria-expanded","false");B.removeAttribute("aria-activedescendant")};\n const open=()=>{P.innerHTML=[...s.options].map((o,k)=>`<div role="option" id="bo${k}" data-k="${k}" aria-selected="${k===s.selectedIndex}"><span>${esc(o.textContent)}</span>${can()?\'<b class="bx" title="목록에서 빼기" aria-hidden="true">×</b>\':""}</div>`).join("");P.hidden=false;B.setAttribute("aria-expanded","true");mark(s.selectedIndex)};\n const set=i=>{if(i===s.selectedIndex||!s.options[i])return;s.selectedIndex=i;for(const n of["input","change"])s.dispatchEvent(new Event(n,{bubbles:true}))};\n const ask=i=>{pick=DATA.setup.bots[i];if(!pick||!can())return;shut();$("bxN").textContent=s.options[i].textContent;$("bxP").textContent="지난 검사 결과는 그대로 남아요. "+(pick.mine?"설정 파일은 bots/.trash 폴더로 옮겨 둬요.":"MARKER에 들어 있는 봇이라 이 목록에서만 안 보이게 해요.");$("bxM").textContent="";A.showModal()};\n B.addEventListener("click",()=>P.hidden?open():shut());B.addEventListener("blur",shut);P.addEventListener("mousedown",e=>e.preventDefault());\n P.addEventListener("mousemove",e=>{const r=e.target.closest("[data-k]");if(r&&+r.dataset.k!==at)mark(+r.dataset.k)});\n P.addEventListener("click",e=>{const r=e.target.closest("[data-k]");if(!r)return;if(e.target.closest(".bx"))ask(+r.dataset.k);else{shut();set(+r.dataset.k)}});\n B.addEventListener("keydown",e=>{if(e.ctrlKey||e.metaKey)return;const n=s.options.length-1,go={ArrowDown:1,ArrowUp:-1,Home:-1e9,End:1e9}[e.key];\n  if(P.hidden){if(go&&e.altKey){e.preventDefault();open()}else if(go){e.preventDefault();set(Math.max(0,Math.min(n,s.selectedIndex+go)))}return}\n  if(go){e.preventDefault();mark(at+go)}else if(e.key==="Enter"||e.key===" "){e.preventDefault();shut();set(at)}else if(e.key==="Delete"){e.preventDefault();ask(at)}else if(e.key==="Escape"){e.preventDefault();e.stopPropagation();shut()}});\n',
    '/* o: list() 줄 글자들 · at() 고른 줄 · set(i) 고르기 · del(i) x를 눌렀을 때 (없으면 x도 없다) · tip(i) 올리면 보이는 글 */\nfunction listPick(B,P,o){let at=0;const N=()=>o.list().length,id=P.id+"-";\n const mark=i=>{const r=[...P.children];at=Math.max(0,Math.min(r.length-1,i));r.forEach((x,k)=>x.classList.toggle("on",k===at));B.setAttribute("aria-activedescendant",id+at);r[at]?.scrollIntoView({block:"nearest"})};\n const shut=()=>{P.hidden=true;B.setAttribute("aria-expanded","false");B.removeAttribute("aria-activedescendant")};\n const open=()=>{P.innerHTML=o.list().map((x,k)=>`<div role="option" id="${id+k}" data-k="${k}" aria-selected="${k===o.at()}"${o.tip?` title="${esc(o.tip(k))}"`:""}><span>${esc(x)}</span>${o.del&&o.can()?\'<b class="bx" title="목록에서 빼기" aria-hidden="true">×</b>\':""}</div>`).join("");P.hidden=false;B.setAttribute("aria-expanded","true");mark(o.at())};\n const set=i=>{if(i!==o.at()&&i>=0&&i<N())o.set(i)},del=i=>{if(o.del&&o.can()){shut();o.del(i)}};\n B.addEventListener("click",()=>P.hidden?open():shut());B.addEventListener("blur",shut);P.addEventListener("mousedown",e=>e.preventDefault());\n P.addEventListener("mousemove",e=>{const r=e.target.closest("[data-k]");if(r&&+r.dataset.k!==at)mark(+r.dataset.k)});\n P.addEventListener("click",e=>{const r=e.target.closest("[data-k]");if(!r)return;if(e.target.closest(".bx"))del(+r.dataset.k);else{shut();set(+r.dataset.k)}});\n B.addEventListener("keydown",e=>{if(e.ctrlKey||e.metaKey)return;const go={ArrowDown:1,ArrowUp:-1,Home:-1e9,End:1e9}[e.key];\n  if(P.hidden){if(go&&e.altKey){e.preventDefault();open()}else if(go){e.preventDefault();set(Math.max(0,Math.min(N()-1,o.at()+go)))}return}\n  if(go){e.preventDefault();mark(at+go)}else if(e.key==="Enter"||e.key===" "){e.preventDefault();shut();set(at)}else if(e.key==="Delete"){e.preventDefault();del(at)}else if(e.key==="Escape"){e.preventDefault();e.stopPropagation();shut()}})}\n{const s=$("sBot"),A=$("bxAsk");let pick=null;\n listPick($("sBotB"),$("botPop"),{list:()=>[...s.options].map(o=>o.textContent),at:()=>s.selectedIndex,can:()=>!!(window.pywebview&&window.pywebview.api),\n  set:i=>{s.selectedIndex=i;for(const n of["input","change"])s.dispatchEvent(new Event(n,{bubbles:true}))},\n  del:i=>{pick=DATA.setup.bots[i];if(!pick)return;$("bxN").textContent=s.options[i].textContent;$("bxP").textContent="지난 검사 결과는 그대로 남아요. "+(pick.mine?"설정 파일은 bots/.trash 폴더로 옮겨 둬요.":"MARKER에 들어 있는 봇이라 이 목록에서만 안 보이게 해요.");$("bxM").textContent="";A.showModal()}});\n',
)
rep(
    '/* 질문 파일 칸 (12/18): 흐린 글자 = 예상 경로 (방금 쓴 파일 → data/ 첫 파일, 치는 중이면 이어지는 이름). Tab으로 채운다 */\nlet LASTQ="";const PICKN={},PICKR={};$("qPv").addEventListener("click",e=>{if(e.target.closest("#qPvAll"))openQS($("sQ").value.trim())});\nfunction qGuess(){const v=$("sQ").value.replace(/\\\\/g,"/"),lo=v.toLowerCase(),c=[...new Set([LASTQ,...(DATA.questionSets||[]).map(s=>s.path)].filter(Boolean))];\n if(!v)return c[0]||"";if(c.some(p=>p.toLowerCase()===lo))return"";\n return c.find(p=>p.toLowerCase().startsWith(lo))||c.find(p=>p.split("/").pop().toLowerCase().includes(lo))||""}\nfunction qGhost(){const v=$("sQ").value,g=qGuess(),pre=g.toLowerCase().startsWith(v.replace(/\\\\/g,"/").toLowerCase());\n $("sQg").innerHTML=g?`<i>${esc(v)}</i><span>${esc(pre?g.slice(v.length):"  → "+g)}</span><kbd>Tab</kbd>`:""}\n$("sQ").addEventListener("keydown",e=>{if(e.key!=="Tab"||e.shiftKey||e.ctrlKey||e.altKey)return;const g=qGuess();if(!g)return;e.preventDefault();$("sQ").value=g;$("sQh").textContent="";setupFill()});\n$("sPick").addEventListener("click",async()=>{const api=window.pywebview&&window.pywebview.api;if(!api)return;const r=await api.pick_questions();if(!r)return;\n if(!r.ok){$("sQh").textContent=r.error;return}$("sQh").textContent="";PICKN[r.path]=r.n;PICKR[r.path]=r.rows;$("sQ").value=r.path;setupFill();$("sQ").focus()});\n',
    '/* 시험지 고르기: 시험지 화면과 같은 목록(DATA.questionSets). 이름이 같은 게 둘이면 경로로 구분한다. 고른 경로는 숨긴 칸(sQ)에 */\nconst qSets=()=>DATA.questionSets||[],qTxt=()=>{const S=qSets();return S.map(s=>(S.filter(x=>x.name===s.name).length>1?s.path:s.name)+" · 질문 "+s.n+"개")},qAt=()=>qSets().findIndex(s=>s.path===$("sQ").value);\nfunction qBtn(){const k=qAt(),n=qSets().length;$("sQT").textContent=k>=0?qTxt()[k]:$("sQ").value||(n?"시험지를 골라 주세요":"아직 시험지가 없어요");$("sQB").title=$("sQ").value;$("sQB").disabled=!n}\nfunction qPut(p){$("sQ").value=p;$("sQ").dispatchEvent(new Event("input"))}\nlistPick($("sQB"),$("qPop"),{list:qTxt,at:qAt,set:i=>qPut(qSets()[i].path),tip:i=>qSets()[i].path});\n$("qPv").addEventListener("click",e=>{if(e.target.closest("#qPvAll"))openQS($("sQ").value)});\n/* 시험지 추가: 새 검사와 시험지 화면이 같이 쓴다. 넣은 시험지는 목록 맨 위에 오고 새 검사에 골라져 있다 */\n{const A=$("qxAsk"),bs=[$("qNew"),$("qsAdd")],can=()=>bs.forEach(b=>b.disabled=!(window.pywebview&&window.pywebview.api));can();addEventListener("pywebviewready",can);\n const say=(h,bad)=>{for(const m of[$("sQh"),$("qsAddM")]){m.classList.toggle("bad",!!bad);m.innerHTML=h}};\n const run=async again=>{bs.forEach(b=>b.disabled=true);try{const r=await window.pywebview.api.add_questions(!!again);if(!r)return;\n   if(r.clash){$("qxP").textContent=`"${r.clash.name}"라는 다른 시험지가 이미 있어요. 그건 그대로 두고, 새 시험지를 "${r.clash.as}"로 넣을까요?`;say("");A.showModal();return}\n   if(!r.ok){say(`<b>${esc(r.error)}</b>`+(r.lines||[]).map(x=>`<span>${esc(x)}</span>`).join(""),true);return}\n   DATA.questionSets=r.sets;qPut(r.path);window.pickQS(r.path);say(r.same?"이미 있는 시험지라 그걸 골랐어요":"시험지를 추가했어요")}\n  catch(x){say("추가하지 못했어요. 창을 다시 열어 주세요",true)}finally{can()}};\n bs.forEach(b=>b.addEventListener("click",()=>run()));$("qxNo").addEventListener("click",()=>A.close());$("qxYes").addEventListener("click",()=>{A.close();run(true)});\n addEventListener("hashchange",()=>say(""))}\n',
)
rep(
    "max=s?s.n:PICKN[q],",
    "max=s&&s.n,",
)
rep(
    'if(id==="sQ")$("sQh").textContent="";setupFill()',
    'if(id==="sQ"){$("sQh").innerHTML="";$("sQh").classList.remove("bad")}setupFill()',
)
rep(
    "const L=limFill();qGhost();",
    "const L=limFill();qBtn();",
)
rep(
    'LASTQ=$("sQ").value.trim(); RUNNING=true',
    "if(r.sets)DATA.questionSets=r.sets;RUNNING=true",
)
rep(
    'rows=((s&&s.rows)||PICKR[q]||[]).slice(0,3),key=rows.length?q+"|"+(s?s.n:PICKN[q]):""',
    'rows=(s&&s.rows||[]).slice(0,3),key=rows.length?q+"|"+s.n:""',
)
rep(
    '<b>질문 ${s?s.n:PICKN[q]}개</b>${s?\'<button type="button" class="lnk" id="qPvAll">시험지 전체 보기 →</button>\':""}',
    '<b>질문 ${s.n}개</b><button type="button" class="lnk" id="qPvAll">시험지 전체 보기 →</button>',
)
rep(
    "/* 고른 시험지 미리보기: 앞의 3개 질문과 정답. data/ 밖에서 고른 파일은 고를 때 받은 줄로 보여 준다 */",
    "/* 고른 시험지 미리보기: 앞의 3개 질문과 정답 */",
)
rep(
    ':!q?"시험지를 골라 주세요"',
    ':!q?(qSets().length?"시험지를 골라 주세요":"시험지 추가를 눌러 파일을 넣어 주세요")',
)
rep(
    "+'<option disabled>문서 근거로 채점 (준비 중)<small> · 문서를 다시 읽고 확인</small></option>';pfFill()}",
    '+\'<option disabled>문서 근거로 채점 (준비 중)<small> · 문서를 다시 읽고 확인</small></option>\';if(!$("sQ").value&&qSets().length)$("sQ").value=qSets()[0].path;pfFill()}',
)
rep(
    '<button class="btn" type="button" id="qsUse" hidden>새 검사에서 열기 →</button></div></div>',
    '<button class="btn" type="button" id="qsAdd">시험지 추가</button></div></div><div class="dcadd qmsg" id="qsAddM" role="status"></div>',
)
rep(
    "#dcAdd:disabled{",
    "#dcAdd:disabled,#qsAdd:disabled{",
)
rep(
    '$("qsUse").hidden=true;$("qsets")',
    '$("qsets")',
)
rep(
    "질문 파일(JSONL)을 data/ 폴더에 넣으면 여기에 보여요. 한 줄에 id · text · gold_answer를 적어요.",
    '오른쪽 위 "시험지 추가"로 질문 파일(JSONL · CSV)을 넣어 주세요. 한 줄에 id · text · gold_answer를 적어요.',
)
rep(
    "MARKER가 봇에게 묻는 질문 파일이에요. data/ 아래 질문 파일(JSONL)을 읽어요. 질문마다 정답과 근거 쪽이 있어요.",
    "MARKER가 봇에게 묻는 질문과 정답이에요. 새 시험지는 시험지 추가로 넣고, 검사는 새 검사에서 골라 돌려요.",
)
rep(
    '$("qsUse").hidden=false;$("qsUse").title=set.path+"을 질문 파일로 넣고 새 검사 화면을 열어요";',
    "",
)
rep(
    ' $("qsUse").addEventListener("click",()=>{const s=QS()[cs];location.hash="setup";route();document.querySelector("[name=qsrc][value=mine]").checked=true;$("sQ").value=s.path;srcFill()});\n',
    "",
)
rep(
    ' let cs=0,qf="all";\n',
    ' let cs=0,qf="all",cp="";\n',
)
rep(
    'if(k>=0){cs=k;qf="all"}location.hash="questions"};',
    'if(k>=0){cs=k;cp=p;qf="all"}location.hash="questions"};\n window.pickQS=p=>{cs=Math.max(0,QS().findIndex(x=>x.path===p));cp=p;qf="all";if(location.hash==="#questions")drawQS()};',
)
rep(
    "if(cs>=S.length)cs=0;const set=S[cs]",
    "{const k=S.findIndex(x=>x.path===cp);cs=k>=0?k:0;cp=S[cs].path}const set=S[cs]",
)
rep(
    'if(b){cs=+b.dataset.s;qf="all";drawQS()}',
    'if(b){cs=+b.dataset.s;cp=QS()[cs].path;qf="all";drawQS()}',
)
rep(
    '  <dialog class="ask badd" id="bAdd"',
    '  <dialog class="ask" id="qxAsk" aria-labelledby="qxT" aria-describedby="qxP">\n    <h2 id="qxT">이름이 같은 시험지가 있어요</h2><p id="qxP"></p>\n    <div class="acts"><button type="button" class="btn" id="qxNo">취소</button><button type="button" class="btn" id="qxYes">새 이름으로 추가</button></div>\n  </dialog>\n  <dialog class="ask badd" id="bAdd"',
)

# 새 검사: 왼쪽은 봇 · 채점, 오른쪽은 질문 (화면 순서와 키보드 순서가 같다)
rep(
    '        <fieldset><legend class="lgt"><span>채점</span><span class="tipw" id="jgTip"><button type="button" class="qm" aria-label="채점 도움말" aria-expanded="false" aria-describedby="jgTipT">?</button><span class="tip" role="tooltip" id="jgTipT"><b>맞고 틀림을 누가 볼까요?</b><span><u>규칙 채점</u> 정답의 숫자와 글자가 봇 답에도 있는지 코드로 봐요. 무료예요.</span><span><u>AI 채점</u> 뜻이 같은지 AI가 읽고, 숫자는 코드로 한 번 더 봐요. OpenAI 키로 비용이 조금 들어요.</span><span><u>문서 근거로 채점</u> 문서를 다시 읽고 확인해요. 준비 중이라 지금은 시험지의 정답으로 채점해요.</span></span></span></legend>\n          <label>채점기<select id="sJudge"></select></label>\n          <div class="fld">LLM<div class="keyrow"><span id="sModel"></span></div></div>\n          <div class="fld">LLM 키<div class="keyrow" id="sKey"></div></div>\n        </fieldset>\n',
    "",
)
rep(
    "        <fieldset><legend><span>질문</span></legend>\n",
    '        <fieldset class="jgf"><legend class="lgt"><span>채점</span><span class="tipw" id="jgTip"><button type="button" class="qm" aria-label="채점 도움말" aria-expanded="false" aria-describedby="jgTipT">?</button><span class="tip" role="tooltip" id="jgTipT"><b>맞고 틀림을 누가 볼까요?</b><span><u>규칙 채점</u> 정답의 숫자와 글자가 봇 답에도 있는지 코드로 봐요. 무료예요.</span><span><u>AI 채점</u> 뜻이 같은지 AI가 읽고, 숫자는 코드로 한 번 더 봐요. OpenAI 키로 비용이 조금 들어요.</span><span><u>문서 근거로 채점</u> 문서를 다시 읽고 확인해요. 준비 중이라 지금은 시험지의 정답으로 채점해요.</span></span></span></legend>\n          <label>채점기<select id="sJudge"></select></label>\n          <div class="fld">LLM<div class="keyrow"><span id="sModel"></span></div></div>\n          <div class="fld">LLM 키<div class="keyrow" id="sKey"></div></div>\n        </fieldset>\n        <fieldset><legend><span>질문</span></legend>\n',
)
rep(
    ".form fieldset:nth-of-type(1){grid-row:1/3}",
    ".form fieldset:nth-of-type(3){grid-column:2;grid-row:1/3}.form .jgf{grid-template-columns:repeat(2,minmax(0,1fr))}.form .jgf>label{grid-column:1/-1}",
)

# 봇 설명서: 모두 선택. 더 보기는 프롬프트를 붙여 넣는 지시문 한 칸
rep(
    '<span>주제 <i class="req dreq">*</i></span>',
    '<span>주제 <small class="dopt">비워 두면 문서를 보고 채워요 (준비 중)</small></span>',
)
rep(
    '<span>대상 <i class="req dreq">*</i></span>',
    '<span>대상 <small class="dopt">비워 두면 문서를 보고 채워요 (준비 중)</small></span>',
)
rep(
    "#setf:not(.bydoc) .dreq{display:none}",
    "#setf:not(.bydoc) .dopt{display:none}.pf label>span:has(.dopt){display:block;height:1.5em;line-height:1.5;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.pf .pfn{margin:6px 0 0;font-size:12px;line-height:1.6;color:var(--mute);overflow-wrap:anywhere}.pf .pfn:empty{display:none}#pfOld{white-space:pre-line}",
)
rep(
    "<small>해야 할 것 · 하면 안 되는 것</small>",
    "<small>봇에 넣은 프롬프트</small>",
)
rep(
    '            <label>해야 할 것<textarea rows="3" data-pf="must" maxlength="1000" placeholder="예: 답할 때 약관 몇 쪽인지 같이 알려 주기"></textarea></label>\n            <label>하면 안 되는 것<textarea rows="3" data-pf="must_not" maxlength="1000" placeholder="예: 약관에 없는 보장을 된다고 말하지 않기"></textarea></label>',
    '            <label class="wide">지시문<textarea rows="7" data-pf="instructions" maxlength="4000" aria-describedby="pfInH" placeholder="봇에 넣은 프롬프트를 그대로 붙여 넣으세요 (예: 너는 보험 상담원이야. 해요체로 답하고, 약관에 없으면 모른다고 해.)"></textarea></label><p class="pfn wide" id="pfInH">4,000자까지 돼요. 비밀번호나 키는 지우고 넣어 주세요.</p><p class="pfn wide" id="pfOld"></p>',
)
rep(
    ".open=!!(v.must||v.must_not);",
    '.open=!!(v.instructions||b&&(b.profile.must||b.profile.must_not));$("pfOld").textContent=b?[["must","해야 할 것"],["must_not","하면 안 되는 것"]].filter(([k])=>b.profile[k]).map(([k,l])=>"전에 적은 "+l+": "+b.profile[k]).join("\\n"):"";',
)
rep(
    "<span>내 시험지로 검사할 때는 비워도 돼요. 적어도 봇은 바뀌지 않아요.</span>",
    "<span>모두 비워도 돼요. 봇에 넣은 프롬프트가 있으면 더 보기에 한 번에 붙여 넣으세요. 적어도 봇은 바뀌지 않아요.</span>",
)

# 문서: 숫자 칸의 선을 위아래에 붙이고, 찾기는 왼쪽 쪽 목록 상자의 머리 줄로
rep(
    "#dcMini{margin-top:14px}",
    "#dcMini{margin-top:14px;border-top:1px solid var(--hair)}#dcMini>div{padding-left:12px}.dcl{border:1px solid var(--hair);border-radius:6px;background:var(--bg2);overflow:hidden;min-width:0}.dcl:has(#dcq[hidden]) .dh{display:none}.dcgrid .dh{box-sizing:border-box;height:57px;padding:0 18px;gap:12px}.dcl .dh{padding:0 12px}.dcl #dcq{margin:0;background:var(--bg)}.dcl .chunks{border-top:0}.dcl .chunk{padding-left:18px}.dcl .chunk:last-child{border-bottom:0}.dcl .chunk:hover{background:color-mix(in srgb,var(--bg3) 50%,transparent)}.dcl .chunk[aria-pressed=true]{background:var(--bg3);box-shadow:inset 3px 0 0 var(--good)}.dcl .chunk[aria-pressed=true] .id{color:var(--ink);font-weight:600}",
)
rep(
    '<div class="dcgrid"><div><input type="search" id="dcq" class="dcsearch"><div class="chunks"',
    '<div class="dcgrid"><div class="dcl"><div class="dh"><input type="search" id="dcq" class="dcsearch"></div><div class="chunks"',
)
rep(
    '"관련 질문"]].map',
    '"못 읽는 쪽 · 그림 쪽을 쓴 질문"]].map',
)
rep(
    '<span class="m">관련 질문 ${x.rel}개</span>',
    '<span class="m">이 쪽을 쓴 질문 ${x.rel}개</span>',
)
rep(
    'ps=r.pages.filter(p=>!ql||p.text.toLowerCase().includes(ql)),top=$("chunks").scrollTop,',
    'ps=r.pages.filter(p=>!ql||p.text.toLowerCase().includes(ql)),top=$("chunks").scrollTop,found=ql&&ps.length&&!ps.some(p=>p.page===dpg)&&(dpg=ps[0].page),',
)
rep(
    '$("chunks").scrollTop=top;\n',
    '$("chunks").scrollTop=top;{const k=[dsel,dpg,ql].join("|"),b=$("chunks"),c=b.querySelector("[aria-pressed=true]");if(c&&b.dataset.at!==k){b.dataset.at=k;const u=c.getBoundingClientRect(),v=b.getBoundingClientRect();if(u.top<v.top||u.bottom>v.bottom)b.scrollTop+=u.top-v.top}}\n',
)

# 글자 크기를 키우면 화면 좌표와 스크롤 값의 단위가 달라 고른 쪽을 지나쳤다. 목록 안의 자리로 잰다
rep(
    "const u=c.getBoundingClientRect(),v=b.getBoundingClientRect();if(u.top<v.top||u.bottom>v.bottom)b.scrollTop+=u.top-v.top}",
    "const y=c.offsetTop-b.firstElementChild.offsetTop,h=c.offsetHeight;if(y<b.scrollTop||y+h>b.scrollTop+b.clientHeight)b.scrollTop=y-h}",
)
rep(
    'if(go)setTimeout(()=>{const c=$("chunks").querySelector("[aria-pressed=true]"),b=$("chunks");if(c)b.scrollTop+=c.getBoundingClientRect().top-b.getBoundingClientRect().top;see()});',
    "if(go)setTimeout(see);",
)

# 시험지 화면에서 질문을 직접 쓴다. 직접 묻기는 메뉴에서만 숨긴다
rep(
    '<a href="#ask" data-v="ask">',
    '<a href="#ask" data-v="ask" hidden>',
)
rep(
    '[{en:"Send the question (Ask)",ko:"질문 보내기 (직접 묻기)"},"Ctrl+Enter"],[{en:"Fill in the suggested path (New check)",ko:"예상 경로 채우기 (새 검사)"},"Tab"]',
    '[{en:"Add another question (Question sets)",ko:"질문 하나 더 쓰기 (시험지)"},"Ctrl+Enter"]',
)
rep(
    '<button class="btn" type="button" id="qsAdd">시험지 추가</button>',
    '<button class="btn ghost" type="button" id="qsMake">질문 직접 쓰기</button><button class="btn" type="button" id="qsAdd">시험지 추가</button>',
)
rep(
    '  <dialog class="ask" id="qxAsk"',
    '  <dialog class="ask badd mk" id="mkD" aria-labelledby="mkT">\n    <form class="form" id="mkF" novalidate><h2 id="mkT">질문 직접 쓰기</h2>\n     <p>질문과 정답만 있으면 돼요. 저장할 때는 봇에게 묻지 않아서 돈이 들지 않아요.</p>\n     <div class="mk2"><label>저장할 곳<select id="mkTo"></select></label><label id="mkNL"><span>새 시험지 이름 <i class="req">*</i></span><input id="mkN" maxlength="60" autocomplete="off" placeholder="예: 주차 안내 질문"></label></div>\n     <ol id="mkL" aria-label="적어 둔 질문"></ol>\n     <label><span>질문 <i class="req">*</i></span><textarea id="mkQ" rows="2" maxlength="2000" placeholder="예: 1회용 컵 보증금은 얼마예요?"></textarea></label>\n     <label><span>정답 <i class="req">*</i></span><textarea id="mkA" rows="2" maxlength="2000" placeholder="예: 1개에 300원"></textarea></label>\n     <div class="mk2 mkd"><label>근거 문서 <input id="mkS" list="mkDocs" autocomplete="off" placeholder="안 적어도 돼요"></label><label>쪽 <input id="mkP" maxlength="60" autocomplete="off" placeholder="예: 11 또는 3, 4"></label></div><datalist id="mkDocs"></datalist>\n     <p class="smsg bad" id="mkM" role="status"></p>\n     <div class="acts"><button type="button" class="tbtn" id="mkMore" title="Ctrl+Enter">하나 더 쓰기</button><button type="button" class="btn ghost" id="mkNo">닫기</button><button type="submit" class="btn" id="mkOk">저장</button></div></form>\n  </dialog>\n  <dialog class="ask" id="qxAsk"',
)
rep(
    ".qmsg{font-size:12.5px;",
    ".btn.btn.btn.ghost{background:transparent;color:var(--ink);border:1px solid var(--hair2)}.mk{width:min(680px,calc(100% - 48px))}.mk .acts .tbtn{margin-right:auto}.mk2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.mk2.mkd{grid-template-columns:minmax(0,2fr) minmax(0,1fr)}.mk textarea{resize:vertical;width:100%;box-sizing:border-box;background:var(--bg2);border:1px solid var(--hair);padding:9px 14px;color:var(--ink);font:13.5px/1.5 var(--ff),system-ui,sans-serif}#mkL{margin:0;padding:0;list-style:none;max-height:190px;overflow:auto;border:1px solid var(--hair);border-radius:6px;font-size:13px}#mkL:empty{display:none}#mkL li{display:grid;grid-template-columns:auto minmax(0,1.5fr) minmax(0,1fr) auto auto;gap:10px;align-items:center;padding:4px 6px 4px 12px}#mkL li+li{border-top:1px solid var(--hair)}#mkL span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#mkL :is(i,.a){font-style:normal;color:var(--mute)}#mkL button{all:unset;cursor:pointer}#mkL button:focus-visible{outline:2px solid var(--lime)}#mkL .lnk{font-size:12px;color:var(--mute);text-decoration:underline}#mkL .bx{width:28px;height:28px;display:grid;place-items:center}.qmsg{font-size:12.5px;",
)
rep(
    "/* 질문 개수: 직접 적는다",
    '/* 질문 직접 쓰기: 여러 개를 적어 두었다가 한 번에 저장한다 (write_questions). 저장 전에 닫아도 적은 것은 남는다 */\n{const D=$("mkD"),M=$("mkM"),B=$("qsMake"),F=["mkQ","mkA","mkS","mkP"].map($),can=()=>{B.disabled=!(window.pywebview&&window.pywebview.api)};can();addEventListener("pywebviewready",can);\n let L=[],busy=false;const say=m=>{M.textContent=m||"";if(m)M.scrollIntoView({block:"nearest"})},docN=d=>d.path.split("/").pop();\n const list=()=>{$("mkL").innerHTML=L.map((r,i)=>`<li><i>${i+1}</i><span title="${esc(r.text)}">${esc(r.text)}</span><span class="a" title="${esc(r.gold)}">${esc(r.gold)}</span><button type="button" class="lnk" data-e="${i}">고치기</button><button type="button" class="bx" data-x="${i}" aria-label="${i+1}번 빼기" title="빼기">×</button></li>`).join("");const n=L.length+(F.some(e=>e.value.trim())?1:0);$("mkOk").textContent=n?n+"개 저장":"저장"};\n const to=()=>{$("mkNL").hidden=!!$("mkTo").value};\n /* 지금 칸에 적은 것을 목록으로. 칸이 모두 비었으면 할 일이 없다 */\n const take=()=>{const [q,a,s,p]=F.map(e=>e.value.trim());if(!q&&!a&&!s&&!p)return true;\n  const bad=!q?["질문을 적어 주세요",0]:!a?["정답을 적어 주세요",1]:L.some(r=>r.text===q)?["같은 질문을 이미 적었어요",0]:null,d=s&&(DATA.documents||[]).find(d=>docN(d)===s||d.name===s);\n  const b2=bad||(s&&!d?["문서 목록에 있는 이름을 골라 주세요",2]:p&&!s?["쪽을 적으려면 근거 문서도 골라 주세요",2]:p&&!/^[\\d\\s,쪽]*\\d[\\d\\s,쪽]*$/.test(p)?["쪽은 숫자로 적어 주세요 (예: 3, 4)",3]:null);\n  if(b2){say(b2[0]);F[b2[1]].focus();return false}\n  L.push({text:q,gold:a,source:d?docN(d):"",pages:(p.match(/\\d+/g)||[]).map(Number)});F.forEach(e=>e.value="");say("");list();return true};\n const more=()=>{if(F.every(e=>!e.value.trim())){say("질문을 적어 주세요");F[0].focus();return}if(take()){F[0].focus();$("mkL").scrollTop=1e6}};\n B.addEventListener("click",()=>{const was=$("mkTo").value,S=qSets(),T=qTxt();\n  $("mkTo").innerHTML=\'<option value="">새 시험지</option>\'+S.map((s,i)=>/\\.csv$/i.test(s.path)?`<option disabled>${esc(T[i])} (CSV는 엑셀에서 고쳐 주세요)</option>`:`<option value="${esc(s.path)}">${esc(T[i])}에 더하기</option>`).join("");\n  if(S.some(s=>s.path===was))$("mkTo").value=was;$("mkDocs").innerHTML=(DATA.documents||[]).map(d=>`<option value="${esc(docN(d))}"></option>`).join("");to();say("");list();D.showModal();(!$("mkTo").value&&!$("mkN").value?$("mkN"):F[0]).focus()});\n $("mkTo").addEventListener("change",()=>{to();say("")});$("mkF").addEventListener("input",list);$("mkNo").addEventListener("click",()=>D.close());$("mkMore").addEventListener("click",more);\n $("mkF").addEventListener("keydown",e=>{if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)){e.preventDefault();more()}else if(e.key==="Enter"&&e.target.tagName==="INPUT")e.preventDefault()});\n $("mkL").addEventListener("click",e=>{const b=e.target.closest("button");if(!b)return;const r=L[+(b.dataset.x??b.dataset.e)];\n  if(b.dataset.e!=null){if(!take())return;[r.text,r.gold,r.source,r.pages.join(", ")].forEach((v,i)=>F[i].value=v)}L=L.filter(x=>x!==r);list();F[0].focus()});\n $("mkF").addEventListener("submit",async e=>{e.preventDefault();if(busy)return;const path=$("mkTo").value,name=$("mkN").value.trim();\n  if(!path&&!name){say("새 시험지 이름을 적어 주세요");$("mkN").focus();return}if(!take())return;if(!L.length){say("질문을 적어 주세요");F[0].focus();return}\n  busy=true;$("mkOk").disabled=true;try{const n=L.length,r=await window.pywebview.api.write_questions(path,name,L);if(!r.ok){say(r.error);return}\n   DATA.questionSets=r.sets;qPut(r.path);window.pickQS(r.path);L=[];$("mkN").value="";$("mkTo").value="";D.close();$("qsAddM").classList.remove("bad");$("qsAddM").textContent=`질문 ${n}개를 저장했어요. 새 검사에 이 시험지가 골라져 있어요`}\n  catch(x){say("저장하지 못했어요. 창을 다시 열어 주세요")}finally{busy=false;$("mkOk").disabled=false}})}\n/* 질문 개수: 직접 적는다',
)

# 쪽이 아주 많은 문서: 보이는 쪽만 파이썬에서 받아 그린다 · 쪽 번호로 바로 가기
rep(
    '<input type="search" id="dcq" class="dcsearch">',
    '<input type="search" id="dcq" class="dcsearch"><input id="dcg" class="dcsearch" inputmode="numeric" maxlength="6" autocomplete="off" placeholder="쪽 번호" aria-label="쪽 번호로 바로 가기" title="쪽 번호를 적으면 바로 가요">',
)
rep(
    ".dcl .dh{padding:0 12px}",
    ".dcl .dh{padding:0 12px;gap:10px}.dcl #dcq{flex:1;min-width:0}.dcl #dcg{flex:none;width:92px;min-width:0;margin:0;background:var(--bg)}#chunks{overflow-anchor:none}.dcl .chunk{height:48px;align-items:center;overflow:hidden}",
)
rep(
    "hard=d=>{const r=DR[d.path];return r&&r.pages?r.pages.filter(p=>p.ocr):[]}",
    "hard=d=>(DR[d.path]||{}).hard||[],done=d=>d.miss||(DR[d.path]&&!DR[d.path].wait)",
)
rep(
    "t.push(x.bad===r.pages.length?",
    "t.push(x.bad===r.n?",
)
rep(
    "const h=hard(x.d),t=[];if(x.bad)",
    "if(r.wait)return'<span class=\"st\">확인하는 중</span>';const h=hard(x.d),t=[];if(x.bad)",
)
rep(
    "n=sel&&!DR[dsel]?sel:(dvis().find(x=>!x.d.miss&&!DR[x.d.path])||{}).d;if(!n)break;",
    "l=dvis(),n=sel&&!DR[dsel]?sel:(l.find(x=>!x.d.miss&&!DR[x.d.path])||l.find(x=>!done(x.d))||{}).d;if(!n)break;const was=DR[n.path];if(was)await new Promise(r=>setTimeout(r,500));",
)
rep(
    'DR[n.path]={error:"읽지 못했어요"}}drawDocs(true)}}',
    'DR[n.path]={error:"읽지 못했어요"}}if(!was||!DR[n.path].wait)drawDocs(true)}}',
)
rep(
    " window.drawDocs=again=>{",
    ' /* 쪽이 천 개가 넘는 문서도 있어서, 글은 파이썬이 들고 있고 화면은 보이는 쪽만 받아 그린다 */\n const RH=48,FD=new Map(),SN=new Map(),TX=new Map();let CUR=null,nbusy=false;\n const dk=(...a)=>[dsel,...a].join("\\n"),dql=()=>dq.trim().toLowerCase(),dlist=()=>{const q=dql();return q?FD.get(dk(q)):Array.from({length:CUR.r.n},(_,i)=>i+1)};\n const span=ps=>{const b=$("chunks"),a=Math.max(0,Math.floor(b.scrollTop/RH/10)*10-10);return[Math.min(a,Math.max(0,ps.length-1)),Math.min(ps.length,a+Math.ceil(b.clientHeight/RH)+30)]};\n const paint=()=>{const ps=dlist(),b=$("chunks"),top=b.scrollTop;if(!ps)return put("chunks",\'<p class="dcmsg">찾는 중이에요.</p>\');if(!ps.length)return put("chunks",\'<p class="dcmsg">찾는 글자가 있는 쪽이 없어요.</p>\');\n  const q=dql(),H=new Map(hard(CUR.d).map(p=>[p.page,p])),[a,z]=span(ps);\n  put("chunks",`<div style="height:${a*RH}px"></div>`+ps.slice(a,z).map(p=>{const n=on(CUR.use,p).length,s=SN.get(dk(p,q));return`<button type="button" class="chunk" data-c="${p}" aria-pressed="${p===dpg}"><span class="id">${p}쪽${dtag(H.get(p))}</span><span class="tx">${s==null?"":esc(s)||"(읽은 글자 없음)"}</span><span class="u">${n?"질문 "+n:""}</span></button>`}).join("")+(z<ps.length?`<div style="height:${(ps.length-z)*RH}px"></div>`:""));b.scrollTop=top};\n const dtag=p=>p?`<span class="ocr">${pic(p)?"그림 많음":"못 읽음"}</span>`:"";\n /* 지금 보이는 데 없는 것을 하나씩 받아 온다. 늘 지금 화면 기준이라, 빨리 넘기면 지나간 쪽은 안 받는다 */\n async function need(){const api=window.pywebview&&window.pywebview.api;if(nbusy||!api)return;nbusy=true;\n  try{while(CUR&&!$("v-docs").hidden){const d=dsel,q=dql(),p=dpg,ps=dlist(),tk=dk(p),fk=dk(q),miss=ps?ps.slice(...span(ps)).filter(p=>!SN.has(dk(p,q))):[];\n   if(p&&!TX.has(tk)){let v=null;try{v=(await api.document_text(d,p)).text}catch(e){}TX.set(tk,v);drawDocs(true)}\n   else if(miss.length){let v={};const ks=miss.map(p=>dk(p,q));try{v=(await api.document_rows(d,miss,q)).rows||{}}catch(e){}miss.forEach((p,i)=>SN.set(ks[i],v[p]??"읽지 못했어요"));if(d===dsel)paint()}\n   else if(!ps){let v={pages:[]};try{v=await api.document_find(d,q)}catch(e){}if(v.wait)await new Promise(r=>setTimeout(r,300));else{FD.set(fk,v.pages||[]);drawDocs(true)}}\n   else break}}finally{nbusy=false}}\n $("chunks").addEventListener("scroll",()=>{if(CUR&&dlist()){paint();need()}});\n {let tm;const G=$("dcg"),jump=()=>{clearTimeout(tm);const p=+G.value.replace(/\\D/g,"");if(!p||!CUR)return;dpick=true;if(p>CUR.r.n)dmiss=`이 문서는 ${CUR.r.n}쪽까지라서 ${p}쪽이 없어요.`;else{dmiss="";dpg=p;const ps=dlist();if(!ps||!ps.includes(p))dq=$("dcq").value="";$("chunks").dataset.at=""}drawDocs()};\n  G.addEventListener("input",()=>{clearTimeout(tm);tm=setTimeout(jump,500)});G.addEventListener("keydown",e=>{if(e.key==="Enter")jump()})}\n window.drawDocs=again=>{CUR=null;',
)
rep(
    "const wait=vis.filter(x=>!x.d.miss&&!DR[x.d.path]).length;",
    "const wait=vis.filter(x=>!done(x.d)).length;",
)
rep(
    '${r&&r.pages?r.pages.length+"쪽":""}',
    '${r&&r.n?r.n+"쪽":""}',
)
rep(
    '$("dcq").hidden=!r||!r.pages;',
    '$("dcq").hidden=$("dcg").hidden=!r||!r.n;',
)
rep(
    "dmiss=w>0&&!r.pages.some(p=>p.page===w)?`이 문서는 ${r.pages.length}쪽까지라서",
    "dmiss=w>r.n?`이 문서는 ${r.n}쪽까지라서",
)
rep(
    '  if(!r.pages.some(p=>p.page===dpg)){const h=hard(d);dpg=(h.find(p=>on(cur.use,p.page).length)||r.pages.find(p=>on(cur.use,p.page).length)||h[0]||r.pages[0]||{}).page}\n  const ql=dq.trim().toLowerCase(),ps=r.pages.filter(p=>!ql||p.text.toLowerCase().includes(ql)),top=$("chunks").scrollTop,found=ql&&ps.length&&!ps.some(p=>p.page===dpg)&&(dpg=ps[0].page),tag=p=>p.ocr?`<span class="ocr">${pic(p)?"그림 많음":"못 읽음"}</span>`:"";\n  put("chunks",ps.map(p=>{const n=on(cur.use,p.page).length,at=ql?Math.max(0,p.text.toLowerCase().indexOf(ql)-20):0;return`<button type="button" class="chunk" data-c="${p.page}" aria-pressed="${p.page===dpg}"><span class="id">${p.page}쪽${tag(p)}</span><span class="tx">${esc(p.text.slice(at,at+160).replace(/\\s+/g," "))||"(읽은 글자 없음)"}</span><span class="u">${n?"질문 "+n:""}</span></button>`}).join("")||\'<p class="dcmsg">찾는 글자가 있는 쪽이 없어요.</p>\');$("chunks").scrollTop=top;{const k=[dsel,dpg,ql].join("|"),b=$("chunks"),c=b.querySelector("[aria-pressed=true]");if(c&&b.dataset.at!==k){b.dataset.at=k;const y=c.offsetTop-b.firstElementChild.offsetTop,h=c.offsetHeight;if(y<b.scrollTop||y+h>b.scrollTop+b.clientHeight)b.scrollTop=y-h}}\n  const p=r.pages.find(x=>x.page===dpg);$("chunkD").hidden=!p;if(p){const us=on(cur.use,p.page),bad=us.some(x=>x.run!=null&&x.gold.includes(p.page)&&wrong(x.verdict));\n  put("chunkD",`<div class="dh"><span>${p.page}쪽${tag(p)}</span><button type="button" class="tbtn" disabled>쪽 그림 (준비 중)</button></div><div class="db">${dmiss?`<p class="dcwho">${dmiss}</p>`:""}${bad?`<p class="dcwho" id="dcWho">${p.ocr?"틀린 답의 정답 쪽인데 글자가 빠졌을 수 있어요. <b>문서 탓일 수 있으니</b> 원본 PDF를 확인해 보세요.":"틀린 답의 정답 쪽인데 글자는 읽혔어요. 아래 글에 정답이 있으면 <b>봇이 틀렸을 가능성이 커요.</b>"}</p>`:""}<div class="blk"><div class="lb"><span>MARKER가 읽은 글</span></div>${p.ocr?`<p class="note" style="color:var(--amber)">${esc(p.why.join(", "))}. 글자가 빠졌을 수 있어요. 그림에서 글자를 읽는 기능은 준비 중이에요.</p>`:""}<div class="dctext" tabindex="0">${esc(p.text)||"(읽은 글자 없음)"}</div></div>\n   <div class="blk"><div class="lb"><span>이 쪽을 근거로 쓴 질문</span><span>${us.length}</span></div>${uses(us,p.page)}</div></div>`)}\n',
    '  const use=cur.use,has1=p=>on(use,p).length>0;if(!(dpg>=1&&dpg<=r.n)){const h=hard(d);dpg=(h.find(p=>has1(p.page))||{}).page||Math.min(...use.flatMap(x=>[...x.gold,...x.bot]).filter(p=>p>=1&&p<=r.n),Infinity);if(dpg===Infinity)dpg=(h[0]||{page:1}).page}\n  CUR={d,r,use};const ql=dql(),ps=dlist();if(ql&&ps&&ps.length&&!ps.includes(dpg))dpg=ps[0];\n  paint();if(ps&&ps.length){const k=[dsel,dpg,ql].join("|"),b=$("chunks"),y=ps.indexOf(dpg)*RH;if(b.dataset.at!==k&&b.clientHeight){b.dataset.at=k;if(y<b.scrollTop||y+RH>b.scrollTop+b.clientHeight){b.scrollTop=y-RH;paint()}}}\n  {const p=dpg,o=hard(d).find(x=>x.page===p),us=on(use,p),tx=TX.get(dk(p)),bad=!r.wait&&us.some(x=>x.run!=null&&x.gold.includes(p)&&wrong(x.verdict));$("chunkD").hidden=false;\n  put("chunkD",`<div class="dh"><span>${p}쪽${dtag(o)}</span><button type="button" class="tbtn" disabled>쪽 그림 (준비 중)</button></div><div class="db">${dmiss?`<p class="dcwho">${dmiss}</p>`:""}${bad?`<p class="dcwho" id="dcWho">${o?"틀린 답의 정답 쪽인데 글자가 빠졌을 수 있어요. <b>문서 탓일 수 있으니</b> 원본 PDF를 확인해 보세요.":"틀린 답의 정답 쪽인데 글자는 읽혔어요. 아래 글에 정답이 있으면 <b>봇이 틀렸을 가능성이 커요.</b>"}</p>`:""}<div class="blk"><div class="lb"><span>MARKER가 읽은 글</span></div>${o?`<p class="note" style="color:var(--amber)">${esc(o.why.join(", "))}. 글자가 빠졌을 수 있어요. 그림에서 글자를 읽는 기능은 준비 중이에요.</p>`:""}<div class="dctext" tabindex="0">${tx===undefined?"읽는 중이에요.":tx===null?"이 쪽을 읽지 못했어요.":esc(tx)||"(읽은 글자 없음)"}</div></div>\n   <div class="blk"><div class="lb"><span>이 쪽을 근거로 쓴 질문</span><span>${us.length}</span></div>${uses(us,p)}</div></div>`)}\n  need();\n',
)
rep(
    'dpg=null;dmiss="";dq=$("dcq").value="";$("chunks").scrollTop=0}',
    'dpg=null;dmiss="";dq=$("dcq").value=$("dcg").value="";[FD,SN,TX].forEach(m=>m.clear());$("chunks").scrollTop=0}',
)
rep(
    'dpg=+b.dataset.c;dmiss="";drawDocs()',
    'dpg=+b.dataset.c;dpick=true;dmiss="";drawDocs()',
)
rep(
    '$("dcq").addEventListener("input",e=>{dq=e.target.value;drawDocs()})',
    '$("dcq").addEventListener("input",e=>{dq=e.target.value;$("chunks").scrollTop=0;$("chunks").dataset.at="";drawDocs()})',
)
rep(
    '$("mkDocs").innerHTML=(DATA.documents||[]).map(d=>`<option value="${esc(docN(d))}"></option>`).join("");to()',
    "names();to()",
)
rep(
    ' const to=()=>{$("mkNL").hidden',
    ' const names=()=>{const q=$("mkS").value.trim().normalize("NFC").toLowerCase();$("mkDocs").innerHTML=(DATA.documents||[]).filter(d=>docN(d).normalize("NFC").toLowerCase().includes(q)).slice(0,20).map(d=>`<option value="${esc(docN(d))}"></option>`).join("")};$("mkS").addEventListener("input",names);\n const to=()=>{$("mkNL").hidden',
)

# 두 문서 목록의 차이가 바로 보이게: 같으면 하나만, 다르면 안 쓰인 문서를 표시
rep(
    "window.drawDocs=again=>{CUR=null;",
    'const dused=()=>rdocs().list.filter(x=>x.d.miss||x.use.length),dsame=()=>{const l=dused();return l.length===DOCS().length&&!l.some(x=>x.d.miss)};\n window.drawDocs=again=>{CUR=null;if(DATA.runs.length&&dview==="all"&&dsame())dview="run";',
)
rep(
    '$("dcView").innerHTML=[["run","이 검사에 쓰인 문서",rdocs().list.filter(x=>x.d.miss||x.use.length).length],["all","전체 문서",all.length]].map(',
    '$("dcView").innerHTML=dsame()?`<span class="m">PC에 있는 문서 ${all.length}개가 모두 이 검사에 쓰였어요.</span>`:[["run","이 검사에 쓰인 문서",dused().length],["all","PC에 있는 전체 문서",all.length]].map(',
)
rep(
    '$("dcList").classList.toggle("long",vis.length>DSHOW);',
    'const inuse=!run&&runs.length?new Set(dused().map(x=>x.d.path)):null;$("dcList").classList.toggle("long",vis.length>DSHOW);',
)
rep(
    '<span class="dnew">방금 추가</span>\':""}</span>',
    '<span class="dnew">방금 추가</span>\':""}${inuse&&!inuse.has(x.d.path)?\'<span class="dnot">이 검사에 안 쓰임</span>\':""}</span>',
)
rep(
    ".dcl .dh{padding:0 12px;gap:10px}",
    ".dnot{margin-left:8px;padding:2px 7px;border:1px solid var(--hair2);border-radius:4px;font-size:11.5px;color:var(--mute);white-space:nowrap}.dcl .dh{padding:0 12px;gap:10px}",
)

# 질문 종류는 쉬운 이름으로 · 고를 것이 하나뿐인 단추와 짧은 문서의 쪽 번호 칸은 숨긴다
rep(
    'const TYK={short:"짧은 질문",condition:"조건 붙은 질문",trap:"문서에 없는 질문",ambiguous:"애매한 질문"}',
    'const TYK={short:"바로 찾기",condition:"조건 따지기",trap:"문서에 없는 것",ambiguous:"애매한 질문",false_premise:"틀린 말 바로잡기"}',
)
rep(
    '$("qchips").innerHTML=F.map(',
    '$("qchips").hidden=new Set(rows.map(r=>r.type||"")).size<2;$("qchips").innerHTML=F.map(',
)
rep(
    '$("dcq").hidden=$("dcg").hidden=!r||!r.n;',
    '$("dcq").hidden=!r||!r.n;$("dcg").hidden=!r||!(r.n>100);',
)

# 문서 폴더 연결: 복사하지 않고 읽고, 새 PDF는 알아서 목록에
rep(
    '<div class="acts"><button class="btn" type="button" id="dcAdd">문서 추가</button></div></div>',
    '<div class="acts"><button class="btn ghost" type="button" id="dcLink" title="폴더를 한 번 골라 두면 그 안의 PDF가 알아서 나와요. 파일은 복사하지 않아요.">폴더 연결</button><button class="btn" type="button" id="dcAdd">문서 추가</button></div></div><p class="dcf" id="dcF" hidden><span id="dcFT" role="status"></span><button type="button" id="dcFx">연결 끊기</button></p>',
)
rep(
    ".dnot{margin-left",
    ".dcf{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline;margin:14px 0 0;font-size:13.5px;color:var(--mute);overflow-wrap:anywhere}.dcf b{color:var(--ink);font-weight:600}.dcf .bad{color:var(--red)}.dcf button{all:unset;cursor:pointer;text-decoration:underline;color:var(--mute)}.dcf button:focus-visible{outline:2px solid var(--lime)}.dwh{display:block;font-size:11.5px;color:var(--mute);overflow-wrap:anywhere}.dnot{margin-left",
)
rep(
    "u:DNEW.has(d.path)?1e9:c.get(d.path)||0",
    "u:DNEW.has(d.path)?1e9:DAUTO.has(d.path)?1e8:c.get(d.path)||0",
)
rep(
    "dsame=()=>{",
    "DAUTO=new Set(),dtwin=()=>{const l=DOCS();if(TW.l!==l){const m=new Map();l.forEach(d=>{const k=dnorm(d.name);m.set(k,(m.get(k)||0)+1)});TW={l,m}}return TW.m},dsame=()=>{",
)
rep(
    " const dused=()=>",
    " let TW={};const dused=()=>",
)
rep(
    "const inuse=!run&&runs.length",
    "const twin=dtwin(),inuse=!run&&runs.length",
)
rep(
    '이 검사에 안 쓰임</span>\':""}</span>',
    '이 검사에 안 쓰임</span>\':""}${DAUTO.has(x.d.path)&&!DNEW.has(x.d.path)?\'<span class="dnew">새로 생김</span>\':""}${twin.get(dnorm(x.d.name))>1?`<span class="dwh">이름이 같은 문서가 또 있어요 · 위치 ${esc(x.d.dir)}</span>`:""}</span>',
)
rep(
    ' $("dcView").addEventListener("click"',
    ' /* 폴더 연결: 파일은 복사하지 않고 파이썬이 폴더를 훑는다. 문서 화면을 보는 동안 다시 훑어 새 PDF를 목록에 넣는다 */\n {const L=$("dcLink"),F=$("dcF"),api=()=>window.pywebview&&window.pywebview.api;let sig="",folder=null,tm,busy=false,first=true;\n  const say=(f,add)=>{folder=f;F.hidden=!f;L.textContent=f?"폴더 바꾸기":"폴더 연결";if(!f)return;const got=DATA.runs.length?dused().filter(x=>x.d.linked).length:0;\n   $("dcFT").innerHTML=f.gone?`<span class="bad">연결한 폴더를 찾을 수 없어요. 옮겼거나 이름을 바꿨는지 확인해 주세요.</span> ${esc(f.path)}`:`연결한 폴더 <b title="${esc(f.path)}">${esc(f.name)}</b> · PDF ${f.n}개${f.more?" (너무 많아서 여기까지만 봐요)":""}${got?` · 이 검사의 문서 ${got}개를 찾았어요`:""}${add?` · 새 PDF ${add}개가 생겼어요`:" · 새 PDF는 알아서 나와요"}`};\n  const take=r=>{let add=0;if(r.documents){const old=new Map(DOCS().map(d=>[d.path,d.v])),now=new Set(r.documents.map(d=>d.path));\n    r.documents.forEach(d=>{if(!d.linked)return;if(!old.has(d.path)){if(!first){DAUTO.add(d.path);add++}}else if(old.get(d.path)!==d.v){delete DR[d.path];if(d.path===dsel)[FD,SN,TX].forEach(m=>m.clear())}});\n    old.forEach((v,p)=>{if(!now.has(p)){delete DR[p];DAUTO.delete(p)}});DATA.documents=r.documents;sig=r.sig}\n   first=!r.folder;if(r.documents||JSON.stringify(folder)!==JSON.stringify(r.folder))say(r.folder,add);if(r.documents&&!$("v-docs").hidden)drawDocs()};\n  const look=async()=>{clearTimeout(tm);const A=api();if(busy||!A||!A.linked_documents)return;busy=true;const t=Date.now();try{take(await A.linked_documents(sig))}catch(e){}finally{busy=false}\n   if(folder)tm=setTimeout(()=>$("v-docs").hidden||document.hidden?wake():look(),Math.max(5000,(Date.now()-t)*10))};\n  const wake=()=>{clearTimeout(tm);tm=setTimeout(()=>$("v-docs").hidden||document.hidden?wake():look(),1000)};\n  const change=async f=>{const A=api();if(!A||L.disabled)return;L.disabled=true;clearTimeout(tm);const was=L.textContent;L.textContent="찾는 중";try{const r=await f(A);if(r&&r.error){$("dcAddM").innerHTML=`<span class="bad">${esc(r.error)}</span>`}else if(r){$("dcAddM").textContent="";DAUTO.clear();first=true;folder=null;take(r)}}\n   catch(e){$("dcAddM").innerHTML=\'<span class="bad">폴더를 연결하지 못했어요. 다시 해 주세요.</span>\'}finally{L.disabled=false;if(L.textContent==="찾는 중")L.textContent=was;look()}};\n  L.disabled=!api();addEventListener("pywebviewready",()=>{L.disabled=false;look()});L.addEventListener("click",()=>change(A=>A.link_folder()));$("dcFx").addEventListener("click",()=>change(A=>A.unlink_folder()));window.lookDocs=look}\n $("dcView").addEventListener("click"',
)
rep(
    '오른쪽 위 "문서 추가"로 PDF를 넣어 주세요.</p><div id="dcBody">',
    '오른쪽 위 "문서 추가"로 PDF를 넣거나 "폴더 연결"로 PDF가 있는 폴더를 골라 주세요.</p><div id="dcBody">',
)

# 봇마다 문서 폴더 하나: 봇을 고르면 그 봇의 문서만
rep(
    '<button class="btn ghost" type="button" id="dcLink" title="폴더를 한 번 골라 두면 그 안의 PDF가 알아서 나와요. 파일은 복사하지 않아요.">폴더 연결</button>',
    "",
)
rep(
    '<p class="dcf" id="dcF" hidden><span id="dcFT" role="status"></span><button type="button" id="dcFx">연결 끊기</button></p>',
    "",
)
rep(
    '<div class="chips" id="dcView"></div><label id="dcRunL">검사 <select id="dcRun"></select></label></div>',
    '<label class="dcs">봇 <select id="dcBot"></select></label><label class="dcs" id="dcRunL">검사 <select id="dcRun"></select></label></div><div class="dcf" id="dcF" hidden><span id="dcFT" role="status"></span><button type="button" class="tbtn" id="dcLink">문서 폴더 연결</button><button type="button" class="tbtn" id="dcFx">연결 끊기</button></div>',
)
rep(
    "#dcRunL{display:flex;",
    ".dcs{display:flex;",
)
rep(
    "#dcRun{max-width:340px;",
    ".dcs select{max-width:340px;",
)
rep(
    ".dcf{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline;margin:14px 0 0;font-size:13.5px;color:var(--mute);overflow-wrap:anywhere}.dcf b{color:var(--ink);font-weight:600}.dcf .bad{color:var(--red)}.dcf button{all:unset;cursor:pointer;text-decoration:underline;color:var(--mute)}.dcf button:focus-visible{outline:2px solid var(--lime)}",
    ".dcf{display:flex;flex-wrap:wrap;gap:8px 10px;align-items:center;margin-top:14px;padding:12px 16px;border:1px solid var(--hair);border-radius:6px;background:var(--bg2);font-size:13.5px;color:var(--mute);overflow-wrap:anywhere}.dcf>span{flex:1 1 320px;min-width:0}.dcf b{color:var(--ink);font-weight:600}.dcf .bad{color:var(--red)}",
)
rep(
    ".dnot{margin-left:8px;padding:2px 7px;border:1px solid var(--hair2);border-radius:4px;font-size:11.5px;color:var(--mute);white-space:nowrap}",
    ".duse{margin-left:8px;padding:2px 7px;border:1px solid var(--hair2);border-radius:4px;font-size:11.5px;color:var(--ink);white-space:nowrap}",
)
rep(
    'PDF를 넣거나 "폴더 연결"로 PDF가 있는 폴더를 골라 주세요.</p>',
    "PDF를 넣어 주세요.</p>",
)
rep(
    'dview="run",drun=null;',
    "drun=null,dbot=null;const LF={},DAUTO=new Set();",
)
rep(
    ' /* 고른 검사에 쓰인 문서: 정답 근거 + 봇이 참고한 문서. PC에 없는 것도 이름으로 넣고, 방금 추가한 것은 늘 보인다 */\n let RC={};const inRun=()=>dview==="run"&&DATA.runs.length>0,rdocs=()=>{const r=DATA.runs[RUN],l=DATA.documents;if(RC.r===r&&RC.l===l&&RC.n===DNEW.size)return RC;\n  const src=new Set();let none=0;r.items.forEach(it=>{if(it.goldSource)src.add(it.goldSource);else if(it.type!=="trap")none++;(it.sources||[]).forEach(s=>s.source&&src.add(s.source))});\n  const S=[...src].sort((a,b)=>b.length-a.length),list=DOCS().filter(d=>DNEW.has(d.path)||S.some(s=>dhit(d,s)));\n  S.forEach(s=>{if(!list.some(d=>dhit(d,s)))list.push({name:String(s).split(/[\\\\/]/).pop().replace(/\\.pdf$/i,""),path:"?"+s,miss:true})});\n  RC={r,l,n:DNEW.size,none,list:list.map(d=>({d,use:duse(d,RUN)}))};return RC};\n',
    ' /* 봇마다 그 봇의 문서만: 연결한 폴더의 문서 + (검사가 있으면) 그 검사가 근거로 쓴 문서. v1 · v2는 이름이 같으니 한 봇이다. dbot이 ""면 직접 추가한 문서 */\n const rbot=r=>(r.items.find(x=>x.bot)||{}).bot||r.name,bruns=b=>DATA.runs.map((r,k)=>k).filter(k=>rbot(DATA.runs[k])===b),dbots=()=>[...new Set([...DATA.runs.map(rbot),...((DATA.setup||{}).bots||[]).map(b=>b.name),...Object.keys(LF)].filter(Boolean))];\n let RC={};const inRun=()=>!!dbot&&!!DATA.runs[RUN]&&rbot(DATA.runs[RUN])===dbot;\n const rdocs=()=>{const run=inRun(),r=run?DATA.runs[RUN]:null,l=DATA.documents;if(RC.r===r&&RC.l===l&&RC.n===DNEW.size&&RC.b===dbot&&RC.q===DATA.questionSets)return RC;\n  const mine=dbot?DOCS().filter(d=>d.linked&&d.bots.includes(dbot)):DOCS().filter(d=>!d.linked),loose=dbot?DOCS().filter(d=>!d.linked):[],src=new Set();let none=0,used=[];\n  if(run){r.items.forEach(it=>{if(it.goldSource)src.add(it.goldSource);else if(it.type!=="trap")none++;(it.sources||[]).forEach(s=>s.source&&src.add(s.source))});\n   /* 봇의 폴더에서 먼저 찾고, 없으면 직접 추가한 문서에서 찾는다 */\n   const add=d=>{if(!used.includes(d))used.push(d)};[...src].sort((a,b)=>b.length-a.length).forEach(s=>{const hit=d=>dhit(d,s),got=mine.filter(hit);(got.length?got:loose.filter(hit)).forEach(add);\n    if(!used.some(hit))used.push({name:String(s).split(/[\\\\/]/).pop().replace(/\\.pdf$/i,""),path:"?"+s,miss:true})})}\n  loose.forEach(d=>{if(DNEW.has(d.path)&&!used.includes(d))used.push(d)});\n  const U=new Set(used),c=run?null:dcount(),list=[...used.map(d=>({d,use:run?duse(d,RUN):[]})),...mine.filter(d=>!U.has(d)).map(d=>({d,use:[],n:c?c.get(d.path)||0:0}))],twin=new Map();\n  list.forEach(({d})=>{const k=dnorm(d.name);twin.set(k,(twin.get(k)||0)+1)});RC={r,l,n:DNEW.size,b:dbot,q:DATA.questionSets,none,list,twin};return RC};\n',
)
rep(
    " const dvis=()=>{const q=dnorm(dname),ok=d=>!q||dnorm(d.name).includes(q);let l;if(inRun())l=rdocs().list.filter(x=>ok(x.d)).map(x=>({...x}));\n  else{const c=dcount();l=DOCS().filter(ok).map(d=>({d,u:DNEW.has(d.path)?1e9:DAUTO.has(d.path)?1e8:c.get(d.path)||0})).sort((a,b)=>b.u-a.u).slice(0,DSHOW).map(({d})=>({d,use:duse(d)}))}\n  return l.map(drank).sort((a,b)=>b.k-a.k||b.rel-a.rel||b.bad-a.bad||b.u-a.u)};\n",
    " /* 방금 추가 → 정답에 쓰인 문서 → 봇이 참고한 문서 → 새로 생긴 문서 → 나머지. 나머지는 DSHOW개까지만 */\n const dfirst=x=>DNEW.has(x.d.path)?4:x.use.some(q=>q.own)?3:x.use.length||x.d.miss?2:DAUTO.has(x.d.path)?1:0;\n const dvis=()=>{const q=dnorm(dname),run=inRun(),l=rdocs().list.filter(x=>!q||dnorm(x.d.name).includes(q)).map(x=>({...x,p:dfirst(x)})).sort((a,b)=>b.p-a.p||(b.n||0)-(a.n||0)),top=l.filter(x=>x.p>1).length;\n  return l.slice(0,Math.max(top,DSHOW)).map(x=>run||x.use.length?x:{...x,use:duse(x.d)}).map(drank).sort((a,b)=>b.p-a.p||b.k-a.k||b.rel-a.rel||b.bad-a.bad||b.u-a.u)};\n",
)
rep(
    " let TW={};const dused=()=>rdocs().list.filter(x=>x.d.miss||x.use.length),DAUTO=new Set(),dtwin=()=>{const l=DOCS();if(TW.l!==l){const m=new Map();l.forEach(d=>{const k=dnorm(d.name);m.set(k,(m.get(k)||0)+1)});TW={l,m}}return TW.m},dsame=()=>{const l=dused();return l.length===DOCS().length&&!l.some(x=>x.d.miss)};\n ",
    "",
)
rep(
    'window.drawDocs=again=>{CUR=null;if(DATA.runs.length&&dview==="all"&&dsame())dview="run";const all=DOCS(),runs=DATA.runs,run=inRun();if(run&&drun!==runs[RUN]){drun=runs[RUN];if(dwant==null&&!dpick)dsel=null;else if(dsel&&!rdocs().list.some(x=>x.d.path===dsel)){dsel=null;dpick=false}}\n  const vis=dvis(),has=all.length>0||vis.length>0||run;$("dcV").hidden=!runs.length;$("dcBody").hidden=!has;$("dcNone").hidden=has;if(!has)return;\n  if(runs.length){$("dcView").innerHTML=dsame()?`<span class="m">PC에 있는 문서 ${all.length}개가 모두 이 검사에 쓰였어요.</span>`:[["run","이 검사에 쓰인 문서",dused().length],["all","PC에 있는 전체 문서",all.length]].map(([k,l,n])=>`<button class="chip" type="button" data-k="${k}" aria-pressed="${dview===k}">${l}<em>${n}</em></button>`).join("");\n   $("dcRunL").hidden=!run;$("dcRun").innerHTML=runs.map((r,k)=>`<option value="${k}"${k===RUN?" selected":""}>${esc(r.name)}</option>`).join("")}\n',
    'window.drawDocs=again=>{CUR=null;const runs=DATA.runs,B=dbots();if(runs.length&&drun!==runs[RUN]){drun=runs[RUN];dbot=rbot(drun);if(dwant==null&&!dpick)dsel=null;else if(dsel&&!rdocs().list.some(x=>x.d.path===dsel)){dsel=null;dpick=false}}\n  if(dbot==null)dbot=B[0]||"";const run=inRun(),all=rdocs().list,vis=dvis(),has=all.length>0||run,own=DOCS().filter(d=>!d.linked).length,mr=bruns(dbot);$("dcV").hidden=!B.length;$("dcBody").hidden=!has;$("dcNone").hidden=has||!!dbot;\n  put("dcBot",[...B.map(b=>[b,b]),["",`직접 추가한 문서 (${own}개)`]].map(([v,l])=>`<option value="${esc(v)}">${esc(l)}</option>`).join(""));$("dcBot").value=dbot;\n  $("dcRunL").hidden=!run;put("dcRun",mr.map(k=>`<option value="${k}">${esc(runs[k].name)}</option>`).join(""));if(run)$("dcRun").value=RUN;dbar();if(!has)return;\n',
)
rep(
    '[[vis.length,(run?"문서":"보이는 문서")+(gone?',
    '[[vis.length,(all.length>vis.length?`보이는 문서 (전체 ${all.length}개)`:"문서")+(gone?',
)
rep(
    "(run?rdocs().list.length:all.length)<=DSHOW",
    "all.length<=DSHOW",
)
rep(
    '[!run&&all.length>DSHOW?`${all.length}개 중 ${vis.length}개를 보여요. 질문이 근거로 쓴 문서가 먼저 나와요.`:""',
    '[all.length>vis.length&&!dname?`${all.length}개 중 ${vis.length}개를 보여요. 정답에 쓰인 문서가 먼저 나와요. 나머지는 이름으로 찾아 주세요.`:""',
)
rep(
    "const twin=dtwin(),inuse=!run&&runs.length?new Set(dused().map(x=>x.d.path)):null;",
    "const twin=rdocs().twin;",
)
rep(
    '${inuse&&!inuse.has(x.d.path)?\'<span class="dnot">이 검사에 안 쓰임</span>\':""}',
    '${run&&x.use.length?`<span class="duse">${x.use.some(q=>q.own)?"정답에 쓰임":"봇이 참고함"}</span>`:""}',
)
rep(
    '"이 검사에는 근거 문서가 적혀 있지 않아요. 전체 문서에서 볼 수 있어요."',
    '"이 검사에는 근거 문서가 적혀 있지 않아요."',
)
rep(
    'window.openDoc=(src,page)=>{dview="run";',
    "window.openDoc=(src,page)=>{dbot=rbot(DATA.runs[RUN]);",
)
rep(
    ' {const L=$("dcLink"),F=$("dcF"),api=()=>window.pywebview&&window.pywebview.api;let sig="",folder=null,tm,busy=false,first=true;\n  const say=(f,add)=>{folder=f;F.hidden=!f;L.textContent=f?"폴더 바꾸기":"폴더 연결";if(!f)return;const got=DATA.runs.length?dused().filter(x=>x.d.linked).length:0;\n   $("dcFT").innerHTML=f.gone?`<span class="bad">연결한 폴더를 찾을 수 없어요. 옮겼거나 이름을 바꿨는지 확인해 주세요.</span> ${esc(f.path)}`:`연결한 폴더 <b title="${esc(f.path)}">${esc(f.name)}</b> · PDF ${f.n}개${f.more?" (너무 많아서 여기까지만 봐요)":""}${got?` · 이 검사의 문서 ${got}개를 찾았어요`:""}${add?` · 새 PDF ${add}개가 생겼어요`:" · 새 PDF는 알아서 나와요"}`};\n  const take=r=>{let add=0;if(r.documents){const old=new Map(DOCS().map(d=>[d.path,d.v])),now=new Set(r.documents.map(d=>d.path));\n    r.documents.forEach(d=>{if(!d.linked)return;if(!old.has(d.path)){if(!first){DAUTO.add(d.path);add++}}else if(old.get(d.path)!==d.v){delete DR[d.path];if(d.path===dsel)[FD,SN,TX].forEach(m=>m.clear())}});\n    old.forEach((v,p)=>{if(!now.has(p)){delete DR[p];DAUTO.delete(p)}});DATA.documents=r.documents;sig=r.sig}\n   first=!r.folder;if(r.documents||JSON.stringify(folder)!==JSON.stringify(r.folder))say(r.folder,add);if(r.documents&&!$("v-docs").hidden)drawDocs()};\n  const look=async()=>{clearTimeout(tm);const A=api();if(busy||!A||!A.linked_documents)return;busy=true;const t=Date.now();try{take(await A.linked_documents(sig))}catch(e){}finally{busy=false}\n   if(folder)tm=setTimeout(()=>$("v-docs").hidden||document.hidden?wake():look(),Math.max(5000,(Date.now()-t)*10))};\n  const wake=()=>{clearTimeout(tm);tm=setTimeout(()=>$("v-docs").hidden||document.hidden?wake():look(),1000)};\n  const change=async f=>{const A=api();if(!A||L.disabled)return;L.disabled=true;clearTimeout(tm);const was=L.textContent;L.textContent="찾는 중";try{const r=await f(A);if(r&&r.error){$("dcAddM").innerHTML=`<span class="bad">${esc(r.error)}</span>`}else if(r){$("dcAddM").textContent="";DAUTO.clear();first=true;folder=null;take(r)}}\n   catch(e){$("dcAddM").innerHTML=\'<span class="bad">폴더를 연결하지 못했어요. 다시 해 주세요.</span>\'}finally{L.disabled=false;if(L.textContent==="찾는 중")L.textContent=was;look()}};\n  L.disabled=!api();addEventListener("pywebviewready",()=>{L.disabled=false;look()});L.addEventListener("click",()=>change(A=>A.link_folder()));$("dcFx").addEventListener("click",()=>change(A=>A.unlink_folder()));window.lookDocs=look}\n $("dcView").addEventListener("click",e=>{const b=e.target.closest(".chip");if(!b||b.dataset.k===dview)return;dview=b.dataset.k;dname=$("dcn").value="";dgo(null,false);$("dcList").scrollTop=0;drawDocs()});\n',
    ' {const L=$("dcLink"),X=$("dcFx"),api=()=>window.pywebview&&window.pywebview.api;let sig="",tm,busy=false,on=false,news={};\n  window.dbar=()=>{const f=LF[dbot];$("dcF").hidden=!dbot;X.hidden=!f;if(!on)L.textContent=f?"폴더 바꾸기":"문서 폴더 연결";\n   put("dcFT",!f?"<b>이 봇의 문서 폴더를 아직 연결하지 않았어요.</b> 봇이 쓰는 PDF가 있는 폴더를 한 번만 골라 두면, 그 문서가 여기에 나와요. 파일은 복사하지 않아요.":f.gone?`<span class="bad">연결한 폴더를 찾을 수 없어요. 옮겼거나 이름을 바꿨는지 확인해 주세요.</span> ${esc(f.path)}`:`문서 폴더 <b title="${esc(f.path)}">${esc(f.name)}</b> · PDF ${f.n}개${f.more?" (너무 많아서 여기까지만 봐요)":""} · ${news[dbot]?`새 PDF ${news[dbot]}개가 생겼어요`:"새 PDF는 알아서 나와요"}`)};\n  /* quiet: 처음 받은 목록이면 "새로 생김"을 붙이지 않는다 */\n  const take=(r,quiet)=>{const had={...LF};Object.keys(LF).forEach(b=>delete LF[b]);Object.assign(LF,r.folders);\n   if(r.documents){const old=new Map(DOCS().map(d=>[d.path,d.v])),now=new Set(r.documents.map(d=>d.path));\n    r.documents.forEach(d=>{if(!d.linked)return;if(!old.has(d.path)){const b=d.bots.find(b=>had[b]&&!had[b].gone&&had[b].path===LF[b].path);if(!quiet&&b){DAUTO.add(d.path);news[b]=(news[b]||0)+1}}else if(old.get(d.path)!==d.v){delete DR[d.path];if(d.path===dsel)[FD,SN,TX].forEach(m=>m.clear())}});\n    old.forEach((v,p)=>{if(!now.has(p)){delete DR[p];DAUTO.delete(p)}});DATA.documents=r.documents;sig=r.sig}\n   if(!$("v-docs").hidden)r.documents?drawDocs():dbar()};\n  const look=async all=>{clearTimeout(tm);const A=api();if(busy||on||!A||!A.linked_documents)return;busy=true;const t=Date.now();try{const r=await A.linked_documents(sig,all===true?null:dbot||null);if(!on)take(r,all===true)}catch(e){}finally{busy=false}wake(Math.max(5000,(Date.now()-t)*10))};\n  const wake=n=>{clearTimeout(tm);tm=setTimeout(()=>$("v-docs").hidden||document.hidden||!LF[dbot]?wake(1000):look(),n)};\n  const change=async f=>{const A=api();if(!A||on||!dbot)return;const b=dbot,m=$("dcAddM");on=L.disabled=X.disabled=true;L.textContent="찾는 중";try{const r=await f(A,b);if(r&&r.error)m.innerHTML=`<span class="bad">${esc(r.error)}</span>`;else if(r){m.textContent="";delete news[b];dpick=false;take(r,true)}}\n   catch(e){m.innerHTML=\'<span class="bad">폴더를 연결하지 못했어요. 다시 해 주세요.</span>\'}finally{on=L.disabled=X.disabled=false;dbar();wake(5000)}};\n  L.disabled=!api();addEventListener("pywebviewready",()=>{L.disabled=false;look(true)});L.addEventListener("click",()=>change((A,b)=>A.link_folder(b)));X.addEventListener("click",()=>change((A,b)=>A.unlink_folder(b)));window.lookDocs=look}\n $("dcBot").addEventListener("change",e=>{dbot=e.target.value;const k=bruns(dbot);if(k.length&&!k.includes(RUN))loadRun(k[0]);drun=DATA.runs[RUN];dname=$("dcn").value="";dgo(null,false);$("dcList").scrollTop=0;drawDocs()});\n',
)
rep(
    'if(!r.added.length&&inRun()&&!rdocs().list.some(x=>x.d.path===f))dview="all",dname=$("dcn").value=DOCS().find(d=>d.path===f).name;else dname=$("dcn").value="";dgo(f,true)}',
    'dname=$("dcn").value="";if(!rdocs().list.some(x=>x.d.path===f)){dbot="";dname=$("dcn").value=DOCS().find(d=>d.path===f).name}dgo(f,true)}',
)

# 봇 고르는 칸에는 봇만 · 정답에 쓴 질문 수는 줄이 맞는 칸 하나로 · 안 붙은 문서는 목록 아래에서
rep(
    " let RC={};const inRun=()=>!!dbot&&!!DATA.runs[RUN]&&rbot(DATA.runs[RUN])===dbot;\n const rdocs=()=>{const run=inRun(),r=run?DATA.runs[RUN]:null,l=DATA.documents;if(RC.r===r&&RC.l===l&&RC.n===DNEW.size&&RC.b===dbot&&RC.q===DATA.questionSets)return RC;\n  const mine=dbot?DOCS().filter(d=>d.linked&&d.bots.includes(dbot)):DOCS().filter(d=>!d.linked),loose=dbot?DOCS().filter(d=>!d.linked):[],src=new Set();let none=0,used=[];\n",
    ' let RC={},AT={},dback="";const inRun=()=>!!dbot&&!!DATA.runs[RUN]&&rbot(DATA.runs[RUN])===dbot;\n /* 직접 추가한 문서가 어느 봇의 것인지: 추가할 때 고른 봇 + 그 봇의 검사가 근거로 쓴 문서 */\n const datt=()=>{const r=DATA.runs,l=DATA.documents;if(AT.r===r&&AT.n===r.length&&AT.l===l)return AT.m;const by=new Map(),m=new Map();\n  r.forEach(x=>{const b=rbot(x);if(!by.has(b))by.set(b,new Set());x.items.forEach(it=>{by.get(b).add(it.goldSource);(it.sources||[]).forEach(s=>by.get(b).add(s.source))})});\n  DOCS().forEach(d=>{if(!d.linked)m.set(d.path,new Set([...(d.bots||[]),...[...by].filter(([,S])=>[...S].some(s=>s&&dhit(d,s))).map(([b])=>b)]))});AT={r,n:r.length,l,m};return m};\n const dfree=()=>{const m=datt();return DOCS().filter(d=>!d.linked&&!m.get(d.path).size)};\n const rdocs=()=>{const run=inRun(),r=run?DATA.runs[RUN]:null,l=DATA.documents;if(RC.r===r&&RC.l===l&&RC.b===dbot&&RC.q===DATA.questionSets&&RC.k===DATA.runs.length)return RC;\n  const at=datt(),mine=dbot?DOCS().filter(d=>(d.bots||[]).includes(dbot)):dfree(),names=new Set(mine.map(d=>dnorm(d.name))),loose=dbot?DOCS().filter(d=>!d.linked&&!mine.includes(d)&&at.get(d.path).has(dbot)):[],src=new Set();let none=0,used=[];\n',
)
rep(
    "  loose.forEach(d=>{if(DNEW.has(d.path)&&!used.includes(d))used.push(d)});\n",
    "",
)
rep(
    "...mine.filter(d=>!U.has(d)).map(",
    "...[...mine,...loose.filter(d=>!names.has(dnorm(d.name)))].filter(d=>!U.has(d)).map(",
)
rep(
    "RC={r,l,n:DNEW.size,b:dbot,",
    "RC={r,l,k:DATA.runs.length,b:dbot,",
)
rep(
    "own=DOCS().filter(d=>!d.linked).length,mr=",
    "free=dfree().length,mr=",
)
rep(
    '$("dcV").hidden=!B.length;',
    'if(dbot)dback=dbot;$("dcV").hidden=!B.length||!dbot;$("dcFree").hidden=!dbot||!free;$("dcFree").textContent=`봇에 안 붙은 문서 ${free}개 보기`;',
)
rep(
    'put("dcBot",[...B.map(b=>[b,b]),["",`직접 추가한 문서 (${own}개)`]].map(([v,l])=>`<option value="${esc(v)}">${esc(l)}</option>`).join(""));$("dcBot").value=dbot;',
    'put("dcBot",B.map(b=>`<option value="${esc(b)}">${esc(b)}</option>`).join(""));if(dbot)$("dcBot").value=dbot;',
)
rep(
    '${run&&x.use.length?`<span class="duse">${x.use.some(q=>q.own)?"정답에 쓰임":"봇이 참고함"}</span>`:""}',
    "",
)
rep(
    '<span class="m">질문 ${x.u}개</span><span>${dst(x)}</span>',
    "${duN(x)}<span>${dst(x)}</span>",
)
rep(
    " const dvis=()=>",
    ' const duN=x=>{const n=x.use.filter(q=>q.own).length;return n?`<span>정답에 쓴 질문 ${n}개</span>`:x.use.length?\'<span class="m">봇이 참고만 함</span>\':\'<span class="m" title="정답에 쓰이지 않았어요">–</span>\'};\n const dvis=()=>',
)
rep(
    ".duse{margin-left:8px;padding:2px 7px;border:1px solid var(--hair2);border-radius:4px;font-size:11.5px;color:var(--ink);white-space:nowrap}",
    ".dlist button{grid-template-columns:minmax(0,1.4fr) 60px 150px minmax(0,1.5fr)}.dcfree{all:unset;cursor:pointer;display:table;margin-top:12px;font-size:13px;color:var(--mute);text-decoration:underline}.dcfree:focus-visible{outline:2px solid var(--lime)}",
)
rep(
    '<button type="button" class="tbtn" id="dcFx">연결 끊기</button></div>',
    '<button type="button" class="tbtn" id="dcFx">연결 끊기</button><button type="button" class="tbtn" id="dcBack">돌아가기</button></div>',
)
rep(
    '$("dcF").hidden=!dbot;X.hidden=!f;',
    '$("dcF").hidden=!dbot&&!dback;L.hidden=!dbot;$("dcBack").hidden=!!dbot;X.hidden=!f;',
)
rep(
    'put("dcFT",!f?',
    'put("dcFT",!dbot?"<b>어느 봇에도 안 붙은 문서예요.</b> 예전에 넣었지만 아직 어떤 봇의 검사에도 쓰이지 않았어요.":!f?',
)
rep(
    ' $("dcBot").addEventListener("change",e=>{dbot=e.target.value;',
    ' $("dcFree").addEventListener("click",()=>{dbot="";dname=$("dcn").value="";dgo(null,false);drawDocs();document.querySelector(".main").scrollTop=0});$("dcBack").addEventListener("click",()=>{$("dcBot").value=dback;$("dcBot").dispatchEvent(new Event("change"))});\n $("dcBot").addEventListener("change",e=>{dbot=e.target.value;',
)
rep(
    "await api.add_documents()",
    'await api.add_documents(dbot||"")',
)
rep(
    'dbot="";dname=$("dcn").value=DOCS().find(d=>d.path===f).name}',
    'dbot=[...(datt().get(f)||[])][0]||"";drun=DATA.runs[RUN];dname=$("dcn").value=DOCS().find(d=>d.path===f).name}',
)
rep(
    '<p class="dcmsg" id="dcNone" hidden>',
    '<p class="dcmsg" id="dcNone" hidden>',
)
rep(
    '<p class="m" id="dcMore"></p><p class="m" id="dcNo"></p><h2 ',
    '<button type="button" class="dcfree" id="dcFree" hidden></button><p class="m" id="dcMore"></p><p class="m" id="dcNo"></p><h2 ',
)

# 비교: 이전을 고르면 같은 봇의 다른 버전이 이후 맨 위에 오고 자동으로 골라진다
rep(
    '/* "이후" 목록: "이전"에 고른 결과는 빼고, 시험지가 같은 결과를 위에 둔다. keep을 쓸 수 있으면 그대로 둔다 */\nfunction cmpAfter(keep){const R=DATA.runs,ia=+$("cA").value,ks=R.map((_,k)=>k).filter(k=>k!==ia),ok=ks.filter(k=>cmpJoin(R[ia],R[k]).length),no=ks.filter(k=>!ok.includes(k));\n const g=(l,xs)=>xs.length?`<optgroup label="${l}">${xs.map(k=>`<option value="${k}">${esc(R[k].name)} · ${esc(judgeText(R[k].markerVersion))}</option>`).join("")}</optgroup>`:"";\n const best=cmpPairs().find(p=>p[0]===ia||p[1]===ia),to=ks.includes(keep)&&(ok.includes(keep)||!ok.length)?keep:best?best[0]===ia?best[1]:best[0]:ks[0];\n $("cB").innerHTML=g("같은 시험지",ok)+g("다른 시험지 (비교 안 됨)",no);$("cB").value=to}\n',
    '/* "이후" 목록: 같은 봇의 다른 버전 → 같은 버전을 다시 검사한 것 → 다른 봇 → 시험지가 달라 비교가 안 되는 것.\n   묶음 안에서는 시험지 전체가 같은 것, 채점기가 같은 것, 높은 버전, 최신 순서. keep이 없으면 맨 위 것을 고른다 */\nconst cbot=r=>(r.bots||r.botVersions).join(),cver=r=>r.botVersions.join(),verUp=(a,b)=>cver(a).localeCompare(cver(b),undefined,{numeric:true});\nfunction cmpAfter(keep){const R=DATA.runs,ia=+$("cA").value,a=R[ia],G=[[],[],[],[]];\n R.forEach((r,k)=>{if(k===ia)return;const n=cmpJoin(a,r).length;G[!n?3:cbot(r)!==cbot(a)?2:cver(r)===cver(a)?1:0].push({k,r,part:+(n!==a.items.length||n!==r.items.length),judge:+(r.markerVersion!==a.markerVersion)})});\n G.forEach(g=>g.sort((x,y)=>x.part-y.part||x.judge-y.judge||verUp(y.r,x.r)||x.k-y.k));const all=G.flat().map(x=>x.k);\n $("cB").innerHTML=["같은 봇의 다른 버전","같은 버전을 다시 검사한 것","다른 봇","시험지가 달라서 비교 안 됨"].map((l,i)=>G[i].length?`<optgroup label="${l}">${G[i].map(({k,r})=>`<option value="${k}">${esc(r.name)} · ${esc(judgeText(r.markerVersion))}</option>`).join("")}</optgroup>`:"").join("");$("cB").value=all.includes(keep)?keep:all[0]}\n',
)
rep(
    "/* 비교할 만한 짝 [이전, 이후]: 시험지가 같고 봇이나 채점 하나만 바뀐 것 →",
    "/* 비교할 만한 짝 [이전, 이후]: 같은 봇의 버전만 바뀐 것(낮은 버전이 이전) → 시험지가 같고 봇이나 채점 하나만 바뀐 것 →",
)
rep(
    "out.push([i,j,n,all?(ch===1?0:1):2])}",
    "own=cbot(a)===cbot(b)&&cver(a)!==cver(b),back=own&&verUp(a,b)>0;out.push([back?j:i,back?i:j,n,all?(ch===1?(own?-1:0):1):2])}",
)
rep(
    '$("cA").addEventListener("change",()=>{cmpAfter(+$("cB").value);',
    '$("cA").addEventListener("change",()=>{cmpAfter();',
)

# 검사 고르기: 폴더 이름 대신 봇 · 질문 수 · 정답률 · 때를 보여 주고, 많으면 찾는 칸이 나온다
rep(
    '<label><span>이전</span><select id="cA"></select></label><i aria-hidden="true">→</i><label><span>이후</span><select id="cB"></select></label>',
    '<div class="rpk"><span id="cAL">이전</span><div class="botpick runpick"><select id="cA" hidden></select><button type="button" class="pickb" id="cAK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cAL cAT"><span id="cAT"></span></button><div class="pickp" id="cAP" hidden></div></div></div><i aria-hidden="true">→</i><div class="rpk"><span id="cBL">이후</span><div class="botpick runpick"><select id="cB" hidden></select><button type="button" class="pickb" id="cBK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBL cBT"><span id="cBT"></span></button><div class="pickp" id="cBP" hidden></div></div></div>',
)
rep(
    '<label class="dcs" id="dcRunL">검사 <select id="dcRun"></select></label>',
    '<div class="dcs" id="dcRunL"><span id="dcRunN">검사</span><div class="botpick runpick"><select id="dcRun" hidden></select><button type="button" class="pickb" id="dcRunK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="dcRunN dcRunT"><span id="dcRunT"></span></button><div class="pickp" id="dcRunP" hidden></div></div></div>',
)
rep(
    ".pickp[hidden]{display:none}",
    ".pickp[hidden]{display:none}.rpk{display:grid;gap:6px;min-width:0}.runpick{width:100%}.dcs .runpick{width:min(400px,60vw)}.dcs .pickb{min-height:30px;font-size:13px}.runpick .pickp{padding-top:0}.runpick .pickp>input{position:sticky;top:0;z-index:1;box-sizing:border-box;width:100%;height:38px;padding:0 11px;border:0;border-bottom:1px solid var(--hair);background:var(--bg);color:var(--ink);font:13.5px var(--ff);outline:none}.runpick .pg{padding:10px 11px 4px;font-size:12px;color:var(--mute)}.runpick .pn{margin:0;padding:12px 11px;font-size:13px;color:var(--mute)}",
)
rep(
    "/* ---- compare ---- */\n",
    '/* ---- 검사 고르기: 이전 · 이후 · 문서의 검사 칸이 같은 모양을 쓴다 ---- */\nconst botOf=r=>(r.bots||r.botVersions).join(", ");\n/* 폴더 이름 대신 알아볼 수 있는 말로: 봇과 버전 · 질문 수 · 정답률 · 언제. 채점기는 섞여 있을 때만 붙인다 */\nfunction runText(r){const p=n=>String(n).padStart(2,"0"),day=k=>{const d=new Date();d.setDate(d.getDate()-k);return p(d.getMonth()+1)+"/"+p(d.getDate())},[d,h]=String(r.modified||"").split(" "),n=r.items.length;\n const when=d&&h?(d===day(0)?"오늘":d===day(1)?"어제":d)+" "+h:"";\n return[botText(r),"질문 "+n+"개",n&&"정답률 "+Math.round(100*r.items.filter(x=>GOOD.has(x.verdict)).length/n)+"%",when,new Set(DATA.runs.map(x=>x.markerVersion)).size>1&&judgeText(r.markerVersion)].filter(Boolean).join(" · ")}\nconst runOpt=k=>`<option value="${k}" title="${esc(DATA.runs[k].name)}">${esc(runText(DATA.runs[k]))}</option>`;\n/* 봇별로 묶는다. 묶음도 그 안도 최근 것부터 (DATA.runs가 최신 순서). 봇이 하나면 묶음 이름은 없다 */\nfunction runOpts(ks){const g=new Map();ks.forEach(k=>{const b=botOf(DATA.runs[k]);g.set(b,[...g.get(b)||[],k])});return g.size<2?ks.map(runOpt).join(""):[...g].map(([b,x])=>`<optgroup label="${esc(b)}">${x.map(runOpt).join("")}</optgroup>`).join("")}\n/* 고른 값은 숨긴 select가 들고 있고, 화면에는 단추와 목록을 그린다. 8개부터 찾는 칸이 나온다 */\nconst runSync=()=>["cA","cB","dcRun"].forEach(i=>{const s=$(i),o=s.selectedOptions[0];$(i+"T").textContent=o?o.textContent:"";$(i+"K").disabled=s.disabled;$(i+"K").title=o?o.title:""});\nfunction runPick(id){const s=$(id),B=$(id+"K"),P=$(id+"P"),W=P.parentElement;let at=0;const rows=()=>[...P.querySelectorAll("[data-k]")],inp=()=>P.querySelector("input");\n const mark=i=>{const r=rows();at=Math.max(0,Math.min(r.length-1,i));r.forEach((x,k)=>x.classList.toggle("on",k===at));const f=inp()||B;if(!r.length){f.removeAttribute("aria-activedescendant");return}f.setAttribute("aria-activedescendant",r[at].id);r[at].scrollIntoView({block:"nearest"})};\n const shut=back=>{P.hidden=true;B.setAttribute("aria-expanded","false");B.removeAttribute("aria-activedescendant");if(back)B.focus()};\n const list=q=>{const w=q.normalize("NFC").toLowerCase().split(/\\s+/).filter(Boolean),L=P.querySelector("[role=listbox]"),row=(o,g)=>{const h=(o.textContent+" "+g+" "+o.title).normalize("NFC").toLowerCase();return w.every(x=>h.includes(x))?`<div role="option" id="${id}-${o.index}" data-k="${o.index}" aria-selected="${o.selected}" title="${esc(o.title)}"><span>${esc(o.textContent)}</span></div>`:""};\n  L.innerHTML=[...s.children].map(e=>{if(e.tagName!=="OPTGROUP")return row(e,"");const r=[...e.children].map(o=>row(o,e.label)).join("");return r&&`<div role="group" aria-label="${esc(e.label)}"><div class="pg" aria-hidden="true">${esc(e.label)}</div>${r}</div>`}).join("")||\'<p class="pn">맞는 검사가 없어요</p>\';mark(Math.max(0,rows().findIndex(r=>r.getAttribute("aria-selected")==="true")))};\n const open=()=>{P.innerHTML=(s.options.length>7?`<input type="text" role="combobox" aria-expanded="true" aria-controls="${id}L" aria-label="검사 찾기" placeholder="봇 이름으로 찾기" autocomplete="off" spellcheck="false">`:"")+`<div role="listbox" id="${id}L" aria-label="검사 목록"></div>`;P.hidden=false;B.setAttribute("aria-expanded","true");list("");const i=inp();if(i){i.addEventListener("input",()=>list(i.value));i.focus({preventScroll:true})}};\n const set=r=>{if(!r)return;const k=+r.dataset.k;shut(true);if(k===s.selectedIndex)return;s.selectedIndex=k;s.dispatchEvent(new Event("change"));runSync()};\n B.addEventListener("click",()=>P.hidden?open():shut());W.addEventListener("focusout",e=>{if(!W.contains(e.relatedTarget))shut()});\n P.addEventListener("mousedown",e=>{if(e.target.tagName!=="INPUT")e.preventDefault()});P.addEventListener("mousemove",e=>{const i=rows().indexOf(e.target.closest("[data-k]"));if(i>=0&&i!==at)mark(i)});P.addEventListener("click",e=>set(e.target.closest("[data-k]")));\n W.addEventListener("keydown",e=>{if(e.ctrlKey||e.metaKey||e.isComposing)return;const go={ArrowDown:1,ArrowUp:-1,PageDown:8,PageUp:-8}[e.key];\n  if(P.hidden){if(go){e.preventDefault();open()}return}\n  if(go){e.preventDefault();mark(at+go)}else if(e.key==="Enter"||e.key===" "&&!inp()){e.preventDefault();set(rows()[at])}else if(e.key==="Escape"){e.preventDefault();e.stopPropagation();shut(true)}})}\n["cA","cB","dcRun"].forEach(runPick);\n\n/* ---- compare ---- */\n',
)
rep(
    'A.dataset.n="";$("fair").innerHTML=\'<span class="bad">비교하려면',
    'A.dataset.n="";runSync();$("fair").innerHTML=\'<span class="bad">비교하려면',
)
rep(
    'const o=t=>`<option>${esc(t)}</option>`;A.innerHTML=o(runs[0]?runs[0].name+" · "+judgeText(runs[0].markerVersion):"아직 결과가 없어요")',
    'const o=t=>`<option>${esc(t)}</option>`;A.innerHTML=o(runs[0]?runText(runs[0]):"아직 결과가 없어요")',
)
rep(
    'const o=runs.map((r,k)=>`<option value="${k}">${esc(r.name)} · ${esc(judgeText(r.markerVersion))}</option>`).join("");A.innerHTML=o;',
    "A.innerHTML=runOpts(runs.map((_,k)=>k));",
)
rep(
    '${G[i].map(({k,r})=>`<option value="${k}">${esc(r.name)} · ${esc(judgeText(r.markerVersion))}</option>`).join("")}',
    '${G[i].map(({k})=>runOpt(k)).join("")}',
)
rep(
    "function compareDraw(){cmpSaveBtn();",
    "function compareDraw(){cmpSaveBtn();runSync();",
)
rep(
    'const ps=cmpPairs().slice(0,3),nm=r=>botText(r)+" · "+judgeText(r.markerVersion)+" · "+r.modified;',
    "const ps=cmpPairs().slice(0,3),nm=runText;",
)
rep(
    " → ${esc(nm(DATA.runs[p[1]]))} · ${p[2]}문항</button>",
    " → ${esc(nm(DATA.runs[p[1]]))}</button>",
)
rep(
    'put("dcRun",mr.map(k=>`<option value="${k}">${esc(runs[k].name)}</option>`).join(""));if(run)$("dcRun").value=RUN;',
    'put("dcRun",mr.map(runOpt).join(""));if(run)$("dcRun").value=RUN;runSync();',
)

# 비교: 검사 대신 봇과 버전으로 고르고, 같은 시험지로 돌린 가장 최근 검사끼리 맞춘다
rep(
    '<div class="pick"><div class="rpk"><span id="cAL">이전</span><div class="botpick runpick"><select id="cA" hidden></select><button type="button" class="pickb" id="cAK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cAL cAT"><span id="cAT"></span></button><div class="pickp" id="cAP" hidden></div></div></div><i aria-hidden="true">→</i><div class="rpk"><span id="cBL">이후</span><div class="botpick runpick"><select id="cB" hidden></select><button type="button" class="pickb" id="cBK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBL cBT"><span id="cBT"></span></button><div class="pickp" id="cBP" hidden></div></div></div></div>',
    '<div class="cbar"><div class="rpk" id="cBotW"><span id="cBotL">봇</span><div class="botpick runpick"><select id="cBot" hidden></select><button type="button" class="pickb" id="cBotK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBotL cBotT"><span id="cBotT"></span></button><div class="pickp" id="cBotP" hidden></div></div></div><div class="rpk" id="cVerW"><span id="cVerL">버전</span><div class="botpick runpick"><select id="cVer" hidden></select><button type="button" class="pickb" id="cVerK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cVerL cVerT"><span id="cVerT"></span></button><div class="pickp" id="cVerP" hidden></div></div></div><span class="cmode"><button type="button" class="tbtn" data-m="ver">버전끼리 비교</button><button type="button" class="tbtn" data-m="bot">다른 봇과 비교</button><button type="button" class="tbtn" data-m="judge">채점기만 바꿔 비교</button></span></div><div class="pick"><div class="cs"><div class="rpk" id="cVAW"><span id="cVAL">이전 버전</span><div class="botpick runpick"><select id="cVA" hidden></select><button type="button" class="pickb" id="cVAK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cVAL cVAT"><span id="cVAT"></span></button><div class="pickp" id="cVAP" hidden></div></div></div><p class="csi"><span id="cAI"></span><button type="button" class="lnk" id="cAM" aria-expanded="false" aria-controls="cAW"></button></p><div id="cAW" hidden><span id="cAL" hidden>검사</span><div class="botpick runpick"><select id="cA" hidden></select><button type="button" class="pickb" id="cAK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cAL cAT"><span id="cAT"></span></button><div class="pickp" id="cAP" hidden></div></div></div></div><i aria-hidden="true">→</i><div class="cs"><div class="rpk" id="cBot2W"><span id="cBot2L">비교할 봇</span><div class="botpick runpick"><select id="cBot2" hidden></select><button type="button" class="pickb" id="cBot2K" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBot2L cBot2T"><span id="cBot2T"></span></button><div class="pickp" id="cBot2P" hidden></div></div></div><div class="rpk" id="cVBW"><span id="cVBL">이후 버전</span><div class="botpick runpick"><select id="cVB" hidden></select><button type="button" class="pickb" id="cVBK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cVBL cVBT"><span id="cVBT"></span></button><div class="pickp" id="cVBP" hidden></div></div></div><p class="csi"><span id="cBI"></span><button type="button" class="lnk" id="cBM" aria-expanded="false" aria-controls="cBW"></button></p><div id="cBW" hidden><span id="cBL" hidden>검사</span><div class="botpick runpick"><select id="cB" hidden></select><button type="button" class="pickb" id="cBK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBL cBT"><span id="cBT"></span></button><div class="pickp" id="cBP" hidden></div></div></div></div></div><p class="ctr" id="cTr" hidden></p>',
)
rep(
    ".rpk{display:grid;gap:6px;min-width:0}",
    ".rpk{display:grid;gap:6px;min-width:0}.rpk[hidden],.ctr[hidden]{display:none}.cbar{display:flex;flex-wrap:wrap;gap:12px 16px;align-items:end;margin-top:22px;font-size:13px;color:var(--mute)}.cbar .rpk{width:min(300px,100%)}.cbar+.pick{margin-top:14px;align-items:start}.cbar+.pick>i{margin-top:25px}.cmode{display:flex;gap:8px;margin-left:auto}.cmode button{min-height:36px}.cmode button:disabled{opacity:.45;cursor:not-allowed}.cs{min-width:0;display:grid;gap:8px}.csi{margin:0;display:flex;flex-wrap:wrap;gap:2px 12px;font-size:12.5px;color:var(--mute)}.ctr{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:baseline;margin:14px 0 0;font-size:13px;color:var(--mute)}.ctr span{white-space:nowrap}.ctr b{font-weight:500;color:var(--ink)}.ctr .on{color:var(--ink);font-weight:600}.ctr .on b{font-weight:600;text-decoration:underline;text-decoration-color:var(--good);text-decoration-thickness:2px;text-underline-offset:4px}",
)
rep(
    "function runText(r){",
    "function runText(r,short){",
)
rep(
    ' return[botText(r),"질문 "',
    ' return[!short&&botText(r),"질문 "',
)
rep(
    'const runOpt=k=>`<option value="${k}" title="${esc(DATA.runs[k].name)}">${esc(runText(DATA.runs[k]))}</option>`;',
    'const runOpt=(k,short)=>`<option value="${k}" title="${esc(DATA.runs[k].name)}">${esc(runText(DATA.runs[k],short))}</option>`;',
)
rep(
    '/* 봇별로 묶는다. 묶음도 그 안도 최근 것부터 (DATA.runs가 최신 순서). 봇이 하나면 묶음 이름은 없다 */\nfunction runOpts(ks){const g=new Map();ks.forEach(k=>{const b=botOf(DATA.runs[k]);g.set(b,[...g.get(b)||[],k])});return g.size<2?ks.map(runOpt).join(""):[...g].map(([b,x])=>`<optgroup label="${esc(b)}">${x.map(runOpt).join("")}</optgroup>`).join("")}\n',
    "",
)
rep(
    "mr.map(runOpt)",
    "mr.map(k=>runOpt(k))",
)
rep(
    '["cA","cB","dcRun"].forEach(i=>{const s=$(i),',
    "RP.forEach(i=>{const s=$(i),",
)
rep(
    "const runSync=()=>",
    'const RP=["cBot","cVer","cVA","cBot2","cVB","cA","cB","dcRun"],runSync=()=>',
)
rep(
    '["cA","cB","dcRun"].forEach(runPick);',
    "RP.forEach(runPick);",
)
rep(
    'aria-label="검사 찾기" placeholder="봇 이름으로 찾기"',
    'aria-label="목록에서 찾기" placeholder="찾기"',
)
rep(
    "맞는 검사가 없어요",
    "맞는 것이 없어요",
)
rep(
    'aria-label="검사 목록"></div>`;',
    'aria-label="고를 목록"></div>`;',
)
rep(
    "A.disabled=B.disabled=runs.length<2;",
    "cBar.forEach(i=>$(i).disabled=runs.length<2);",
)
rep(
    ' if(runs.length<2){$("qgH").hidden=true;$("qsp").classList.add("no");CK=[];const o=t=>`<option>${esc(t)}</option>`;A.innerHTML=o(runs[0]?runText(runs[0]):"아직 결과가 없어요");B.innerHTML=o("비교할 결과가 없어요");A.dataset.n="";runSync();',
    ' if(runs.length<2){$("qgH").hidden=true;$("qsp").classList.add("no");CK=[];CS=null;A.dataset.n="";cShow();$("cBot").innerHTML=`<option>${esc(runs[0]?cbot(runs[0]):"아직 결과가 없어요")}</option>`;$("cVA").innerHTML=runs[0]?`<option>${esc(cvn(runs[0]))}</option>`:"<option>–</option>";$("cVB").innerHTML="<option>비교할 결과가 없어요</option>";runSync();',
)
rep(
    "A.innerHTML=runOpts(runs.map((_,k)=>k));const p=cmpPairs()[0]||[1,0];A.value=p[0];cmpAfter(p[1]);CQ=0}",
    "cSet(...cFirst());CQ=0}",
)
rep(
    '/* "이후" 목록: 같은 봇의 다른 버전 → 같은 버전을 다시 검사한 것 → 다른 봇 → 시험지가 달라 비교가 안 되는 것.\n   묶음 안에서는 시험지 전체가 같은 것, 채점기가 같은 것, 높은 버전, 최신 순서. keep이 없으면 맨 위 것을 고른다 */\nconst cbot=r=>(r.bots||r.botVersions).join(),cver=r=>r.botVersions.join(),verUp=(a,b)=>cver(a).localeCompare(cver(b),undefined,{numeric:true});\nfunction cmpAfter(keep){const R=DATA.runs,ia=+$("cA").value,a=R[ia],G=[[],[],[],[]];\n R.forEach((r,k)=>{if(k===ia)return;const n=cmpJoin(a,r).length;G[!n?3:cbot(r)!==cbot(a)?2:cver(r)===cver(a)?1:0].push({k,r,part:+(n!==a.items.length||n!==r.items.length),judge:+(r.markerVersion!==a.markerVersion)})});\n G.forEach(g=>g.sort((x,y)=>x.part-y.part||x.judge-y.judge||verUp(y.r,x.r)||x.k-y.k));const all=G.flat().map(x=>x.k);\n $("cB").innerHTML=["같은 봇의 다른 버전","같은 버전을 다시 검사한 것","다른 봇","시험지가 달라서 비교 안 됨"].map((l,i)=>G[i].length?`<optgroup label="${l}">${G[i].map(({k})=>runOpt(k)).join("")}</optgroup>`:"").join("");$("cB").value=all.includes(keep)?keep:all[0]}\n',
    '/* 비교는 검사가 아니라 버전으로 고른다. CS = 무엇끼리(ver 버전 · bot 다른 봇 · judge 채점기) · 봇 · 양쪽 버전.\n   실제로 비교하는 검사 두 개의 번호는 cA · cB가 들고 있다: 두 버전이 같은 시험지로 돌린 가장 최근 검사끼리 */\nlet CS=null;const cBar=["cBot","cVer","cVA","cBot2","cVB","cA","cB"];\nconst cbot=r=>(r.bots||r.botVersions).join(", "),cver=r=>r.botVersions.join(", "),cvn=r=>{const b=cbot(r),v=cver(r);return v.startsWith(b+" ")?v.slice(b.length+1):botText(r)};\nconst cRuns=(b,v,j)=>DATA.runs.map((_,k)=>k).filter(k=>{const r=DATA.runs[k];return cbot(r)===b&&(v==null||cver(r)===v)&&(j==null||r.markerVersion===j)});\nconst cBots=()=>[...new Set(DATA.runs.map(cbot))],cVers=b=>[...new Set(cRuns(b).map(k=>cver(DATA.runs[k])))].sort((x,y)=>y.localeCompare(x,undefined,{numeric:true})),cJs=(b,v)=>[...new Set(cRuns(b,v).map(k=>DATA.runs[k].markerVersion))];\n/* 시험지가 같은지 빨리 보려고 문항 번호와 질문을 한 줄로 이어 둔다 */\nconst CSG=new WeakMap(),csig=r=>{let s=CSG.get(r.items);if(s==null){s=r.items.map(x=>x.id+"\\u0001"+(x.question||"")).sort().join("\\u0002");CSG.set(r.items,s)}return s};\n/* 양쪽 후보에서 [이전, 이후] 고르기: 시험지와 채점기가 같은 가장 최근 것 → 시험지만 같은 것 → 문항이 일부만 겹치는 것 → 없으면 null.\n   번호가 작을수록 최근 검사다. 같은 버전끼리면 이전이 더 옛날 검사여야 한다 */\nfunction cMatch(xs,ys){const R=DATA.runs,same=xs.some(i=>ys.includes(i)),ok=(i,j)=>same?i>j:i!==j;let soft=null;\n for(const j of ys)for(const i of xs)if(ok(i,j)&&R[i].items.length&&csig(R[i])===csig(R[j])){if(R[i].markerVersion===R[j].markerVersion)return[i,j];soft=soft||[i,j]}\n if(soft)return soft;for(const j of ys)for(const i of xs)if(ok(i,j)&&cmpJoin(R[i],R[j]).length)return[i,j];return null}\n/* 그 봇의 가장 높은 버전과, 같은 시험지로 돌린 바로 앞 버전 */\nfunction cLast(b){const V=cVers(b);for(let y=0;y<V.length;y++)for(let x=y+1;x<V.length;x++){const p=cMatch(cRuns(b,V[x]),cRuns(b,V[y]));if(p)return p}return null}\nconst cAgain=b=>{for(const v of cVers(b)){const k=cRuns(b,v),p=k.length>1&&cMatch(k,k);if(p)return p}return null};\nfunction cOther(b,v){const mine=v==null?cRuns(b):cRuns(b,v);for(const o of cBots())if(o!==b)for(const w of cVers(o)){const p=cMatch(mine,cRuns(o,w));if(p)return p}return null}\nfunction cJudge(b){for(const v of cVers(b)){const J=cJs(b,v);for(let y=0;y<J.length;y++)for(let x=y+1;x<J.length;x++){const p=cMatch(cRuns(b,v,J[x]),cRuns(b,v,J[y]));if(p)return p}}return null}\n/* 처음 고를 짝: 최근에 검사한 봇부터 버전끼리 → 같은 버전을 다시 검사한 것 → 다른 봇 */\nfunction cFirst(){for(const f of[cLast,cAgain,cOther])for(const b of cBots()){const p=f(b);if(p)return p}return[1,0]}\n/* 검사 두 개에 맞춰 고르는 칸을 모두 채운다 */\nfunction cSet(i,j,mode){const a=DATA.runs[i],b=DATA.runs[j];CS={mode:cbot(a)!==cbot(b)?"bot":cver(a)===cver(b)&&a.markerVersion!==b.markerVersion?"judge":mode==="judge"&&cver(a)===cver(b)?"judge":"ver",bot:cbot(a),bot2:cbot(b),va:cver(a),vb:cver(b),ja:a.markerVersion,jb:b.markerVersion};cFill(i,j)}\nconst cSides=()=>{const J=CS.mode==="judge";return[cRuns(CS.bot,CS.va,J?CS.ja:null),cRuns(CS.mode==="bot"?CS.bot2:CS.bot,CS.vb,J?CS.jb:null)]};\n/* 고른 버전에 맞는 검사를 다시 짝짓는다. 같이 돌린 시험지가 없으면 각자 가장 최근 검사를 두고 화면이 알려 준다 */\nfunction cPair(){const[xs,ys]=cSides(),p=cMatch(xs,ys)||[xs[0],ys.find(k=>k!==xs[0])??ys[0]];cFill(...p);CQ=0;compareDraw()}\nfunction cShow(){const m=CS?CS.mode:"ver";$("cVerW").hidden=m!=="judge";$("cBot2W").hidden=m!=="bot";for(const s of["A","B"]){$("c"+s+"I").textContent="";$("c"+s+"M").hidden=true;if(!CS)$("c"+s+"W").hidden=true}\n $("cVAL").textContent=m==="judge"?"이전 채점기":m==="bot"?"버전":"이전 버전";$("cVBL").textContent=m==="judge"?"이후 채점기":m==="bot"?"버전":"이후 버전";$("cTr").hidden=true;\n document.querySelectorAll(".cmode button").forEach(b=>{const k=b.dataset.m;b.hidden=k===m||!CS;if(!CS)return;const no=k==="bot"?cBots().length<2&&"다른 봇의 검사가 아직 없어요":k==="judge"?!cJudge(CS.bot)&&"같은 버전을 다른 채점기로 검사한 것이 아직 없어요":!cLast(CS.bot)&&!cAgain(CS.bot)&&"이 봇은 비교할 다른 검사가 아직 없어요";b.disabled=!!no;b.title=no||""})}\nfunction cFill(i,j){const R=DATA.runs,m=CS.mode,o=(v,l,on)=>`<option value="${esc(v)}"${v===on?" selected":""}>${esc(l)}</option>`,vs=(b,on,skip)=>cVers(b).filter(v=>v!==skip).map(v=>o(v,cvn(R[cRuns(b,v)[0]]),on)).join("");\n cShow();$("cBot").innerHTML=cBots().map(b=>o(b,b,CS.bot)).join("");$("cBot2").innerHTML=cBots().filter(b=>b!==CS.bot).map(b=>o(b,b,CS.bot2)).join("");\n if(m==="judge"){const J=(on,skip)=>cJs(CS.bot,CS.va).filter(x=>x!==skip).map(x=>o(x,judgeText(x),on)).join("");$("cVer").innerHTML=cVers(CS.bot).filter(v=>cJs(CS.bot,v).length>1).map(v=>o(v,cvn(R[cRuns(CS.bot,v)[0]]),CS.va)).join("");$("cVA").innerHTML=J(CS.ja);$("cVB").innerHTML=J(CS.jb,CS.ja)}\n else{$("cVA").innerHTML=vs(CS.bot,CS.va);$("cVB").innerHTML=m==="bot"?vs(CS.bot2,CS.vb):vs(CS.bot,CS.vb,CS.va)+(cRuns(CS.bot,CS.va).length>1?o(CS.va,cvn(R[i])+" (다시 검사한 것)",CS.vb):"")}\n cSides().forEach((ks,n)=>{const s=n?"B":"A",k=n?j:i,b=$("c"+s+"M");$("c"+s).innerHTML=ks.map(q=>runOpt(q,true)).join("");$("c"+s).value=k;$("c"+s+"I").textContent=runText(R[k],true);b.hidden=ks.length<2;if(ks.length<2)$("c"+s+"W").hidden=true;b.setAttribute("aria-expanded",String(!$("c"+s+"W").hidden));b.textContent=$("c"+s+"W").hidden?`이 버전의 다른 검사 ${ks.length-1}개`:"접기"});\n cTrend(j);runSync()}\n/* 버전별 정답률 한 줄: 지금 비교하는 시험지 · 채점기로 돌린 가장 최근 검사만 잇는다 */\nfunction cTrend(j){const E=$("cTr"),r=DATA.runs[j];if(CS.mode!=="ver")return;const V=cVers(CS.bot).reverse(),miss=[],P=[];\n V.forEach(v=>{const k=cRuns(CS.bot,v,r.markerVersion).find(k=>csig(DATA.runs[k])===csig(r));if(k==null)miss.push(cvn(DATA.runs[cRuns(CS.bot,v)[0]]));else{const x=DATA.runs[k];P.push([v,cvn(x),Math.round(100*x.items.filter(y=>GOOD.has(y.verdict)).length/x.items.length)])}});\n if(P.length<3)return;E.hidden=false;E.innerHTML="<span>버전별 정답률</span>"+P.map(([v,l,p],n)=>`<span class="${v===CS.va||v===CS.vb?"on":""}">${n?"→ ":""}${esc(l)} <b>${p}%</b></span>`).join("")+(miss.length?`<span>· 이 시험지로 검사하지 않은 버전: ${esc(miss.join(", "))}</span>`:"")}\n',
)
rep(
    "/* 비교할 만한 짝 [이전, 이후]: 같은 봇의 버전만 바뀐 것(낮은 버전이 이전) → 시험지가 같고 봇이나 채점 하나만 바뀐 것 → 시험지만 같은 것 → 일부만 겹치는 것, 그 안에서는 최신 먼저 */\nfunction cmpPairs(){const R=DATA.runs,out=[];for(let j=0;j<R.length;j++)for(let i=j+1;i<R.length;i++){const a=R[i],b=R[j],n=cmpJoin(a,b).length;if(!n)continue;\n  const all=n===a.items.length&&n===b.items.length,ch=(a.botVersions.join()!==b.botVersions.join())+(a.markerVersion!==b.markerVersion);own=cbot(a)===cbot(b)&&cver(a)!==cver(b),back=own&&verUp(a,b)>0;out.push([back?j:i,back?i:j,n,all?(ch===1?(own?-1:0):1):2])}\n return out.sort((x,y)=>x[3]-y[3])}\n",
    '/* 시험지가 달라 비교가 안 될 때 권할 짝: 그 봇의 버전끼리 → 같은 버전 다시 검사 → 다른 봇 */\nconst cmpPairs=()=>[cLast(CS.bot),cAgain(CS.bot),cOther(CS.bot),cFirst()].filter((p,k,A)=>p&&cmpJoin(DATA.runs[p[0]],DATA.runs[p[1]]).length&&A.findIndex(q=>q&&q+""===p+"")===k);\n',
)
rep(
    "고른 두 결과는 시험지가 달라서 비교할 문항이 없어요.",
    "고른 두 검사는 시험지가 달라서 비교할 문항이 없어요.",
)
rep(
    '$("cA").value=b.dataset.a;cmpAfter(+b.dataset.b);CQ=0;compareDraw()});$("cA").addEventListener("change",()=>{cmpAfter();CQ=0;compareDraw()});',
    'cSet(+b.dataset.a,+b.dataset.b);CQ=0;compareDraw()});\n{const on=(id,f)=>$(id).addEventListener("change",e=>f(e.target.value));\n on("cBot",b=>{const p=CS.mode==="bot"?cOther(b):CS.mode==="judge"?cJudge(b):null,q=p||cLast(b)||cAgain(b)||cOther(b);if(q)cSet(...q);else{const k=cRuns(b);cSet(k[1]??k[0],k[0]);if(k.length<2)cSet(k[0],DATA.runs.findIndex((_,n)=>n!==k[0]))}CQ=0;compareDraw()});\n on("cVer",v=>{CS.va=CS.vb=v;const J=cJs(CS.bot,v);CS.ja=J[1];CS.jb=J[0];cPair()});\n on("cVA",v=>{if(CS.mode==="judge"){CS.ja=v;if(CS.jb===v)CS.jb=cJs(CS.bot,CS.va).find(x=>x!==v)}else{CS.va=v;if(CS.mode==="ver"&&CS.vb===v)CS.vb=cVers(CS.bot).find(x=>x!==v)??v}cPair()});\n on("cVB",v=>{CS[CS.mode==="judge"?"jb":"vb"]=v;cPair()});\n on("cBot2",b=>{CS.bot2=b;CS.vb=cVers(b).find(v=>cMatch(cRuns(CS.bot,CS.va),cRuns(b,v)))??cVers(b)[0];cPair()});\n /* 펼친 목록에서 검사를 직접 고르면, 다른 쪽은 시험지가 다를 때만 맞는 것으로 바꾼다 */\n const own=n=>v=>{let p=[+$("cA").value,+$("cB").value];const S=cSides();if(p[0]===p[1]||!cmpJoin(DATA.runs[p[0]],DATA.runs[p[1]]).length)p=(n?cMatch(S[0].filter(k=>k!==+v),[+v]):cMatch([+v],S[1].filter(k=>k!==+v)))||p;if(p[0]===p[1])p[1-n]=S[1-n].find(k=>k!==+v)??p[1-n];cFill(...p);CQ=0;compareDraw()};on("cA",own(0));on("cB",own(1));\n for(const s of["A","B"])$("c"+s+"M").addEventListener("click",()=>{$("c"+s+"W").hidden=!$("c"+s+"W").hidden;cFill(+$("cA").value,+$("cB").value)});\n document.querySelector(".cmode").addEventListener("click",e=>{const m=e.target.dataset.m;if(!m)return;const b=CS.bot;\n  if(m==="bot"){const p=cOther(b,cVers(b)[0])||cOther(b);if(p)cSet(...p);else{const o=cBots().find(x=>x!==b);cSet(cRuns(b)[0],cRuns(o)[0])}}else{const p=m==="judge"?cJudge(b):cLast(b)||cAgain(b);if(p)cSet(...p)}CQ=0;compareDraw()})}\n',
)
rep(
    '$("cB").addEventListener("change",compareDraw);',
    "",
)

rep(
    ".cmode button{min-height:36px}",
    ".cmode button{box-sizing:border-box;min-height:34px;font-size:12.5px;color:var(--mute)}.cmode button:not(:disabled):hover{color:var(--ink)}",
)
rep(
    "const p=f(b);if(p)return p}return[1,0]}",
    "const p=f(b);if(p)return f===cOther?p.sort((x,y)=>y-x):p}return[1,0]}",
)
rep(
    " · 이전 · ${esc(a.name)}</span>",
    ' · <span title="${esc(a.name)}">이전 · ${esc(cName(a))}</span></span>',
)
rep(
    "<span>이후 · ${esc(z.name)}</span>",
    '<span title="${esc(z.name)}">이후 · ${esc(cName(z))}</span>',
)
rep(
    "let CS=null;const cBar=",
    'let CS=null;const cName=r=>CS.mode==="judge"?judgeText(r.markerVersion):CS.mode==="bot"?botText(r):cvn(r),cBar=',
)
rep(
    "<p>두 검사를 나란히 놓고 달라진 답을 봐요.</p>",
    "<p>두 버전을 나란히 놓고 달라진 답을 봐요.</p>",
)
rep(
    "<span><u>두 검사 고르기</u> 같은 시험지로 돌린 결과 두 개를 골라요. 봇이나 채점기 중 하나만 바꿔야 공정해요.</span>",
    "<span><u>버전 고르기</u> 봇과 두 버전을 고르면, 같은 시험지로 돌린 가장 최근 검사끼리 비교해요. 봇이나 채점기 중 하나만 바꿔야 공정해요.</span>",
)

rep(
    '</span></div><div class="pick"><div class="cs">',
    '</span></div><div class="cs">',
)
rep(
    '<div class="cbar"><div class="rpk" id="cBotW">',
    '<div class="pick cpk"><div class="cs"><div class="rpk" id="cBotW">',
)
rep(
    ".cbar{display:flex;flex-wrap:wrap;gap:12px 16px;align-items:end;margin-top:22px;font-size:13px;color:var(--mute)}.cbar .rpk{width:min(300px,100%)}.cbar+.pick{margin-top:14px;align-items:start}.cbar+.pick>i{margin-top:25px}.cmode{display:flex;gap:8px;margin-left:auto}.cmode button{box-sizing:border-box;min-height:34px;font-size:12.5px;color:var(--mute)}.cmode button:not(:disabled):hover{color:var(--ink)}.cmode button:disabled{opacity:.45;cursor:not-allowed}",
    ".cpk{grid-template-columns:minmax(0,.8fr) minmax(0,1fr) auto minmax(0,1fr);align-items:start}.cpk>i{margin-top:25px}.cmode{display:flex;flex-wrap:wrap;gap:2px 14px}.cmode button{all:unset;cursor:pointer;font-size:12.5px;color:var(--mute);text-decoration:underline;text-underline-offset:3px}.cmode button[hidden]{display:none}.cmode button:hover{color:var(--ink)}.cmode button:disabled{color:var(--dim);text-decoration:none;cursor:not-allowed}.cmode button:focus-visible{outline:2px solid var(--lime);outline-offset:2px}@media(max-width:900px){.cpk{grid-template-columns:minmax(0,1fr) auto minmax(0,1fr)}.cpk>.cs:first-child{grid-column:1/-1}}.side2 .lb{justify-content:flex-start;gap:4px 12px}",
)

rep(
    "#v-compare>.qsp:not(.no){flex:1 0 240px;",
    "#v-compare>.qsp:not(.no){flex:1 0 200px;",
)
rep(
    ".side2 .lb{justify-content:flex-start;gap:4px 12px}",
    ".side2 .lb{justify-content:flex-start;align-items:center;gap:4px 12px}",
)

# 비교: 이전 [봇][버전] → 이후 [봇][버전] 네 칸, 버전별 정답률은 꺾은선, 비교할 것이 없으면 새 검사로
rep(
    '<div class="pick cpk"><div class="cs"><div class="rpk" id="cBotW"><span id="cBotL">봇</span><div class="botpick runpick"><select id="cBot" hidden></select><button type="button" class="pickb" id="cBotK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBotL cBotT"><span id="cBotT"></span></button><div class="pickp" id="cBotP" hidden></div></div></div><div class="rpk" id="cVerW"><span id="cVerL">버전</span><div class="botpick runpick"><select id="cVer" hidden></select><button type="button" class="pickb" id="cVerK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cVerL cVerT"><span id="cVerT"></span></button><div class="pickp" id="cVerP" hidden></div></div></div><span class="cmode"><button type="button" class="tbtn" data-m="ver">버전끼리 비교</button><button type="button" class="tbtn" data-m="bot">다른 봇과 비교</button><button type="button" class="tbtn" data-m="judge">채점기만 바꿔 비교</button></span></div><div class="cs"><div class="rpk" id="cVAW"><span id="cVAL">이전 버전</span><div class="botpick runpick"><select id="cVA" hidden></select><button type="button" class="pickb" id="cVAK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cVAL cVAT"><span id="cVAT"></span></button><div class="pickp" id="cVAP" hidden></div></div></div><p class="csi"><span id="cAI"></span><button type="button" class="lnk" id="cAM" aria-expanded="false" aria-controls="cAW"></button></p><div id="cAW" hidden><span id="cAL" hidden>검사</span><div class="botpick runpick"><select id="cA" hidden></select><button type="button" class="pickb" id="cAK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cAL cAT"><span id="cAT"></span></button><div class="pickp" id="cAP" hidden></div></div></div></div><i aria-hidden="true">→</i><div class="cs"><div class="rpk" id="cBot2W"><span id="cBot2L">비교할 봇</span><div class="botpick runpick"><select id="cBot2" hidden></select><button type="button" class="pickb" id="cBot2K" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBot2L cBot2T"><span id="cBot2T"></span></button><div class="pickp" id="cBot2P" hidden></div></div></div><div class="rpk" id="cVBW"><span id="cVBL">이후 버전</span><div class="botpick runpick"><select id="cVB" hidden></select><button type="button" class="pickb" id="cVBK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cVBL cVBT"><span id="cVBT"></span></button><div class="pickp" id="cVBP" hidden></div></div></div><p class="csi"><span id="cBI"></span><button type="button" class="lnk" id="cBM" aria-expanded="false" aria-controls="cBW"></button></p><div id="cBW" hidden><span id="cBL" hidden>검사</span><div class="botpick runpick"><select id="cB" hidden></select><button type="button" class="pickb" id="cBK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBL cBT"><span id="cBT"></span></button><div class="pickp" id="cBP" hidden></div></div></div></div></div><p class="ctr" id="cTr" hidden></p>',
    '<div class="pick cpk"><div class="cs"><div class="rpk"><span id="cBotL">이전 봇</span><div class="botpick runpick"><select id="cBot" hidden></select><button type="button" class="pickb" id="cBotK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBotL cBotT"><span id="cBotT"></span></button><div class="pickp" id="cBotP" hidden></div></div></div><div class="rpk"><span id="cVAL">이전 버전</span><div class="botpick runpick"><select id="cVA" hidden></select><button type="button" class="pickb" id="cVAK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cVAL cVAT"><span id="cVAT"></span></button><div class="pickp" id="cVAP" hidden></div></div></div><p class="csi"><span id="cAI"></span><button type="button" class="lnk" id="cAM" aria-expanded="false" aria-controls="cAW"></button></p><div class="csw" id="cAW" hidden><span id="cAL" hidden>이전 검사</span><div class="botpick runpick"><select id="cA" hidden></select><button type="button" class="pickb" id="cAK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cAL cAT"><span id="cAT"></span></button><div class="pickp" id="cAP" hidden></div></div></div></div><i aria-hidden="true">→</i><div class="cs"><div class="rpk"><span id="cBot2L">이후 봇</span><div class="botpick runpick"><select id="cBot2" hidden></select><button type="button" class="pickb" id="cBot2K" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBot2L cBot2T"><span id="cBot2T"></span></button><div class="pickp" id="cBot2P" hidden></div></div></div><div class="rpk"><span id="cVBL">이후 버전</span><div class="botpick runpick"><select id="cVB" hidden></select><button type="button" class="pickb" id="cVBK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cVBL cVBT"><span id="cVBT"></span></button><div class="pickp" id="cVBP" hidden></div></div></div><p class="csi"><span id="cBI"></span><button type="button" class="lnk" id="cBM" aria-expanded="false" aria-controls="cBW"></button></p><div class="csw" id="cBW" hidden><span id="cBL" hidden>이후 검사</span><div class="botpick runpick"><select id="cB" hidden></select><button type="button" class="pickb" id="cBK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBL cBT"><span id="cBT"></span></button><div class="pickp" id="cBP" hidden></div></div></div></div></div><p class="cjg" id="cJg" hidden><button type="button" class="lnk">채점기만 바꿔 비교</button></p><div class="ctr" id="cTr" hidden></div>',
)
rep(
    ".rpk[hidden],.ctr[hidden]{display:none}.cpk{grid-template-columns:minmax(0,.8fr) minmax(0,1fr) auto minmax(0,1fr);align-items:start}.cpk>i{margin-top:25px}.cmode{display:flex;flex-wrap:wrap;gap:2px 14px}.cmode button{all:unset;cursor:pointer;font-size:12.5px;color:var(--mute);text-decoration:underline;text-underline-offset:3px}.cmode button[hidden]{display:none}.cmode button:hover{color:var(--ink)}.cmode button:disabled{color:var(--dim);text-decoration:none;cursor:not-allowed}.cmode button:focus-visible{outline:2px solid var(--lime);outline-offset:2px}@media(max-width:900px){.cpk{grid-template-columns:minmax(0,1fr) auto minmax(0,1fr)}.cpk>.cs:first-child{grid-column:1/-1}}.side2 .lb{justify-content:flex-start;align-items:center;gap:4px 12px}.cs{min-width:0;display:grid;gap:8px}.csi{margin:0;display:flex;flex-wrap:wrap;gap:2px 12px;font-size:12.5px;color:var(--mute)}.ctr{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:baseline;margin:14px 0 0;font-size:13px;color:var(--mute)}.ctr span{white-space:nowrap}.ctr b{font-weight:500;color:var(--ink)}.ctr .on{color:var(--ink);font-weight:600}.ctr .on b{font-weight:600;text-decoration:underline;text-decoration-color:var(--good);text-decoration-thickness:2px;text-underline-offset:4px}",
    ".cpk{align-items:start}.cpk>i{margin-top:25px}.cs{min-width:0;display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:8px}.csi,.csw{grid-column:1/-1}.csi{margin:0;display:flex;flex-wrap:wrap;gap:2px 12px;font-size:12.5px;color:var(--mute)}.cjg{margin:10px 0 0}@media(max-width:1000px){.pick.cpk{grid-template-columns:minmax(0,1fr);gap:10px}.cpk>i{margin:0;line-height:1;transform:rotate(90deg);justify-self:center}}.pickp [aria-disabled=true]{color:var(--dim)}.pickp [data-k] small{flex:none;font-size:12px;color:var(--mute)}.pf0{display:flex;flex-wrap:wrap;gap:4px 12px;padding:9px 11px;border-top:1px solid var(--hair);font-size:12.5px;color:var(--mute)}.ctr[hidden],.cjg[hidden],.csw[hidden]{display:none}.ctr{margin:16px 0 0}.ctrh{display:flex;flex-wrap:wrap;gap:2px 14px;font-size:12.5px;color:var(--mute)}.ctrs{overflow-x:auto;overflow-y:hidden;margin-top:2px}.ctrs svg{display:block;font:12.5px var(--ff)}.ctrs line{stroke:var(--hair2);stroke-width:1.5}.ctrs line.on{stroke:var(--good);stroke-width:2}.ctrs text{fill:var(--mute);text-anchor:middle}.ctrs circle{fill:var(--bg);stroke:var(--dim);stroke-width:1.5}.ctrs g{cursor:pointer;outline:none}.ctrs rect{fill:transparent}.ctrs g:hover text{fill:var(--ink)}.ctrs g:hover circle{stroke:var(--ink)}.ctrs g:focus-visible rect{stroke:var(--lime);stroke-width:2}.ctrs g.on text{fill:var(--ink);font-weight:600}.ctrs g.on circle{fill:var(--good);stroke:var(--good)}",
)
rep(
    '"cBot","cVer","cVA","cBot2","cVB","cA","cB","dcRun"],runSync',
    '"cBot","cVA","cBot2","cVB","cA","cB","dcRun"],runSync',
)
rep(
    'aria-selected="${o.selected}" title="${esc(o.title)}"><span>${esc(o.textContent)}</span></div>`',
    'aria-selected="${o.selected}"${o.disabled?\' aria-disabled="true"\':""} title="${esc(o.title)}"><span>${esc(o.textContent)}</span>${o.dataset.why?`<small>${esc(o.dataset.why)}</small>`:""}</div>`',
)
rep(
    'aria-label="고를 목록"></div>`;',
    'aria-label="고를 목록"></div>`+(s.dataset.foot?`<div class="pf0"><span>${esc(s.dataset.foot)}</span><button type="button" class="lnk" data-new>이 시험지로 새 검사</button></div>`:"");',
)
rep(
    "const set=r=>{if(!r)return;const k=",
    'const set=r=>{if(!r||r.getAttribute("aria-disabled"))return;const k=',
)
rep(
    'P.addEventListener("click",e=>set(e.target.closest("[data-k]")));',
    'P.addEventListener("click",e=>{if(e.target.closest("[data-new]")){shut();cNew()}else set(e.target.closest("[data-k]"))});',
)
rep(
    '/* 비교는 검사가 아니라 버전으로 고른다. CS = 무엇끼리(ver 버전 · bot 다른 봇 · judge 채점기) · 봇 · 양쪽 버전.\n   실제로 비교하는 검사 두 개의 번호는 cA · cB가 들고 있다: 두 버전이 같은 시험지로 돌린 가장 최근 검사끼리 */\nlet CS=null;const cName=r=>CS.mode==="judge"?judgeText(r.markerVersion):CS.mode==="bot"?botText(r):cvn(r),cBar=["cBot","cVer","cVA","cBot2","cVB","cA","cB"];\nconst cbot=r=>(r.bots||r.botVersions).join(", "),cver=r=>r.botVersions.join(", "),cvn=r=>{const b=cbot(r),v=cver(r);return v.startsWith(b+" ")?v.slice(b.length+1):botText(r)};\nconst cRuns=(b,v,j)=>DATA.runs.map((_,k)=>k).filter(k=>{const r=DATA.runs[k];return cbot(r)===b&&(v==null||cver(r)===v)&&(j==null||r.markerVersion===j)});\nconst cBots=()=>[...new Set(DATA.runs.map(cbot))],cVers=b=>[...new Set(cRuns(b).map(k=>cver(DATA.runs[k])))].sort((x,y)=>y.localeCompare(x,undefined,{numeric:true})),cJs=(b,v)=>[...new Set(cRuns(b,v).map(k=>DATA.runs[k].markerVersion))];\n/* 시험지가 같은지 빨리 보려고 문항 번호와 질문을 한 줄로 이어 둔다 */\nconst CSG=new WeakMap(),csig=r=>{let s=CSG.get(r.items);if(s==null){s=r.items.map(x=>x.id+"\\u0001"+(x.question||"")).sort().join("\\u0002");CSG.set(r.items,s)}return s};\n/* 양쪽 후보에서 [이전, 이후] 고르기: 시험지와 채점기가 같은 가장 최근 것 → 시험지만 같은 것 → 문항이 일부만 겹치는 것 → 없으면 null.\n   번호가 작을수록 최근 검사다. 같은 버전끼리면 이전이 더 옛날 검사여야 한다 */\nfunction cMatch(xs,ys){const R=DATA.runs,same=xs.some(i=>ys.includes(i)),ok=(i,j)=>same?i>j:i!==j;let soft=null;\n for(const j of ys)for(const i of xs)if(ok(i,j)&&R[i].items.length&&csig(R[i])===csig(R[j])){if(R[i].markerVersion===R[j].markerVersion)return[i,j];soft=soft||[i,j]}\n if(soft)return soft;for(const j of ys)for(const i of xs)if(ok(i,j)&&cmpJoin(R[i],R[j]).length)return[i,j];return null}\n/* 그 봇의 가장 높은 버전과, 같은 시험지로 돌린 바로 앞 버전 */\nfunction cLast(b){const V=cVers(b);for(let y=0;y<V.length;y++)for(let x=y+1;x<V.length;x++){const p=cMatch(cRuns(b,V[x]),cRuns(b,V[y]));if(p)return p}return null}\nconst cAgain=b=>{for(const v of cVers(b)){const k=cRuns(b,v),p=k.length>1&&cMatch(k,k);if(p)return p}return null};\nfunction cOther(b,v){const mine=v==null?cRuns(b):cRuns(b,v);for(const o of cBots())if(o!==b)for(const w of cVers(o)){const p=cMatch(mine,cRuns(o,w));if(p)return p}return null}\nfunction cJudge(b){for(const v of cVers(b)){const J=cJs(b,v);for(let y=0;y<J.length;y++)for(let x=y+1;x<J.length;x++){const p=cMatch(cRuns(b,v,J[x]),cRuns(b,v,J[y]));if(p)return p}}return null}\n/* 처음 고를 짝: 최근에 검사한 봇부터 버전끼리 → 같은 버전을 다시 검사한 것 → 다른 봇 */\nfunction cFirst(){for(const f of[cLast,cAgain,cOther])for(const b of cBots()){const p=f(b);if(p)return f===cOther?p.sort((x,y)=>y-x):p}return[1,0]}\n/* 검사 두 개에 맞춰 고르는 칸을 모두 채운다 */\nfunction cSet(i,j,mode){const a=DATA.runs[i],b=DATA.runs[j];CS={mode:cbot(a)!==cbot(b)?"bot":cver(a)===cver(b)&&a.markerVersion!==b.markerVersion?"judge":mode==="judge"&&cver(a)===cver(b)?"judge":"ver",bot:cbot(a),bot2:cbot(b),va:cver(a),vb:cver(b),ja:a.markerVersion,jb:b.markerVersion};cFill(i,j)}\nconst cSides=()=>{const J=CS.mode==="judge";return[cRuns(CS.bot,CS.va,J?CS.ja:null),cRuns(CS.mode==="bot"?CS.bot2:CS.bot,CS.vb,J?CS.jb:null)]};\n/* 고른 버전에 맞는 검사를 다시 짝짓는다. 같이 돌린 시험지가 없으면 각자 가장 최근 검사를 두고 화면이 알려 준다 */\nfunction cPair(){const[xs,ys]=cSides(),p=cMatch(xs,ys)||[xs[0],ys.find(k=>k!==xs[0])??ys[0]];cFill(...p);CQ=0;compareDraw()}\nfunction cShow(){const m=CS?CS.mode:"ver";$("cVerW").hidden=m!=="judge";$("cBot2W").hidden=m!=="bot";for(const s of["A","B"]){$("c"+s+"I").textContent="";$("c"+s+"M").hidden=true;if(!CS)$("c"+s+"W").hidden=true}\n $("cVAL").textContent=m==="judge"?"이전 채점기":m==="bot"?"버전":"이전 버전";$("cVBL").textContent=m==="judge"?"이후 채점기":m==="bot"?"버전":"이후 버전";$("cTr").hidden=true;\n document.querySelectorAll(".cmode button").forEach(b=>{const k=b.dataset.m;b.hidden=k===m||!CS;if(!CS)return;const no=k==="bot"?cBots().length<2&&"다른 봇의 검사가 아직 없어요":k==="judge"?!cJudge(CS.bot)&&"같은 버전을 다른 채점기로 검사한 것이 아직 없어요":!cLast(CS.bot)&&!cAgain(CS.bot)&&"이 봇은 비교할 다른 검사가 아직 없어요";b.disabled=!!no;b.title=no||""})}\nfunction cFill(i,j){const R=DATA.runs,m=CS.mode,o=(v,l,on)=>`<option value="${esc(v)}"${v===on?" selected":""}>${esc(l)}</option>`,vs=(b,on,skip)=>cVers(b).filter(v=>v!==skip).map(v=>o(v,cvn(R[cRuns(b,v)[0]]),on)).join("");\n cShow();$("cBot").innerHTML=cBots().map(b=>o(b,b,CS.bot)).join("");$("cBot2").innerHTML=cBots().filter(b=>b!==CS.bot).map(b=>o(b,b,CS.bot2)).join("");\n if(m==="judge"){const J=(on,skip)=>cJs(CS.bot,CS.va).filter(x=>x!==skip).map(x=>o(x,judgeText(x),on)).join("");$("cVer").innerHTML=cVers(CS.bot).filter(v=>cJs(CS.bot,v).length>1).map(v=>o(v,cvn(R[cRuns(CS.bot,v)[0]]),CS.va)).join("");$("cVA").innerHTML=J(CS.ja);$("cVB").innerHTML=J(CS.jb,CS.ja)}\n else{$("cVA").innerHTML=vs(CS.bot,CS.va);$("cVB").innerHTML=m==="bot"?vs(CS.bot2,CS.vb):vs(CS.bot,CS.vb,CS.va)+(cRuns(CS.bot,CS.va).length>1?o(CS.va,cvn(R[i])+" (다시 검사한 것)",CS.vb):"")}\n cSides().forEach((ks,n)=>{const s=n?"B":"A",k=n?j:i,b=$("c"+s+"M");$("c"+s).innerHTML=ks.map(q=>runOpt(q,true)).join("");$("c"+s).value=k;$("c"+s+"I").textContent=runText(R[k],true);b.hidden=ks.length<2;if(ks.length<2)$("c"+s+"W").hidden=true;b.setAttribute("aria-expanded",String(!$("c"+s+"W").hidden));b.textContent=$("c"+s+"W").hidden?`이 버전의 다른 검사 ${ks.length-1}개`:"접기"});\n cTrend(j);runSync()}\n/* 버전별 정답률 한 줄: 지금 비교하는 시험지 · 채점기로 돌린 가장 최근 검사만 잇는다 */\nfunction cTrend(j){const E=$("cTr"),r=DATA.runs[j];if(CS.mode!=="ver")return;const V=cVers(CS.bot).reverse(),miss=[],P=[];\n V.forEach(v=>{const k=cRuns(CS.bot,v,r.markerVersion).find(k=>csig(DATA.runs[k])===csig(r));if(k==null)miss.push(cvn(DATA.runs[cRuns(CS.bot,v)[0]]));else{const x=DATA.runs[k];P.push([v,cvn(x),Math.round(100*x.items.filter(y=>GOOD.has(y.verdict)).length/x.items.length)])}});\n if(P.length<3)return;E.hidden=false;E.innerHTML="<span>버전별 정답률</span>"+P.map(([v,l,p],n)=>`<span class="${v===CS.va||v===CS.vb?"on":""}">${n?"→ ":""}${esc(l)} <b>${p}%</b></span>`).join("")+(miss.length?`<span>· 이 시험지로 검사하지 않은 버전: ${esc(miss.join(", "))}</span>`:"")}\n',
    '/* 비교는 검사가 아니라 봇과 버전으로 고른다. CS = 양쪽의 봇 · 버전 (a 이전, b 이후).\n   실제로 비교하는 검사 두 개의 번호는 cA · cB가 들고 있다: 두 버전이 같은 시험지로 돌린 가장 최근 검사끼리 */\nlet CS=null;const cBar=["cBot","cVA","cBot2","cVB","cA","cB"];\nconst cbot=r=>(r.bots||r.botVersions).join(", "),cver=r=>r.botVersions.join(", "),cvn=r=>{const b=cbot(r),v=cver(r);return v.startsWith(b+" ")?v.slice(b.length+1):botText(r)};\n/* 답 칸 위에 붙는 이름: 다른 것만 적는다 (버전 · 봇 · 채점기) */\nconst cName=r=>CS.ba!==CS.bb?botText(r):CS.judge?judgeText(r.markerVersion):cvn(r);\nconst cRuns=(b,v,j)=>DATA.runs.map((_,k)=>k).filter(k=>{const r=DATA.runs[k];return cbot(r)===b&&(v==null||cver(r)===v)&&(j==null||r.markerVersion===j)});\nconst cBots=()=>[...new Set(DATA.runs.map(cbot))],cVers=b=>[...new Set(cRuns(b).map(k=>cver(DATA.runs[k])))].sort((x,y)=>y.localeCompare(x,undefined,{numeric:true}));\n/* 같은 봇이면 이후는 이전보다 높은 버전만 (높은 것부터) */\nconst cUp=(b,v)=>{const V=cVers(b);return V.slice(0,Math.max(0,V.indexOf(v)))};\n/* 시험지마다 번호를 붙여 둔다 (문항 번호와 질문이 모두 같으면 같은 시험지). 두 시험지가 겹치는지도 한 번만 센다 */\nconst CSG=new WeakMap(),CSN=new Map(),CJN=new Map(),csig=r=>{let s=CSG.get(r.items);if(s==null){const k=r.items.map(x=>x.id+"\\u0001"+(x.question||"")).sort().join("\\u0002");if(!CSN.has(k))CSN.set(k,CSN.size);CSG.set(r.items,s=CSN.get(k))}return s};\nconst cHit=(a,b)=>{const k=csig(a)+","+csig(b);let v=CJN.get(k);if(v==null)CJN.set(k,v=cmpJoin(a,b).length>0);return v};\n/* 양쪽 후보에서 [이전, 이후] 고르기: 시험지와 채점기가 같은 가장 최근 것 → 시험지만 같은 것 → 문항이 일부만 겹치는 것 → 없으면 null.\n   번호가 작을수록 최근 검사다. 같은 버전끼리면 이전이 더 옛날 검사여야 한다 */\nfunction cMatch(xs,ys){const R=DATA.runs,S=new Set(ys),same=xs.some(i=>S.has(i)),ok=(i,j)=>same?i>j:i!==j;let soft=null;\n for(const j of ys)for(const i of xs)if(ok(i,j)&&R[i].items.length&&csig(R[i])===csig(R[j])){if(R[i].markerVersion===R[j].markerVersion)return[i,j];soft=soft||[i,j]}\n if(soft)return soft;for(const j of ys)for(const i of xs)if(ok(i,j)&&cHit(R[i],R[j]))return[i,j];return null}\n/* 그 봇의 가장 높은 버전과, 같은 시험지로 돌린 바로 앞 버전 */\nfunction cLast(b){const V=cVers(b);for(let y=0;y<V.length;y++)for(let x=y+1;x<V.length;x++){const p=cMatch(cRuns(b,V[x]),cRuns(b,V[y]));if(p)return p}return null}\nconst cAgain=b=>{for(const v of cVers(b)){const k=cRuns(b,v),p=k.length>1&&cMatch(k,k);if(p)return p}return null};\n/* 다른 봇 o와: 지금 고른 버전 v부터, 안 되면 아무 버전이나. o는 높은 버전부터 */\nfunction cWith(b,o,v){for(const mine of[v==null?null:cRuns(b,v),cRuns(b)])if(mine)for(const w of cVers(o)){const p=cMatch(mine,cRuns(o,w));if(p)return p}return null}\nconst cOther=b=>{for(const o of cBots())if(o!==b){const p=cWith(b,o);if(p)return p}return null};\n/* 채점기만 다른 짝: 같은 봇 · 같은 버전 · 같은 시험지 */\nfunction cJudge(b){const R=DATA.runs;for(const v of cVers(b)){const K=cRuns(b,v);for(const j of K)for(const i of K)if(i>j&&R[i].markerVersion!==R[j].markerVersion&&csig(R[i])===csig(R[j]))return[i,j]}return null}\n/* 처음 고를 짝: 최근에 검사한 봇부터 버전끼리 → 같은 버전을 다시 검사한 것 → 다른 봇 */\nfunction cFirst(){for(const f of[cLast,cAgain,cOther])for(const b of cBots()){const p=f(b);if(p)return f===cOther?p.sort((x,y)=>y-x):p}return[1,0]}\n/* 검사 두 개에 맞춰 네 칸을 모두 채운다. 같은 봇이면 낮은 버전이 이전 */\nfunction cSet(i,j){let a=DATA.runs[i],b=DATA.runs[j];if(cbot(a)===cbot(b)&&cUp(cbot(a),cver(b)).includes(cver(a))){[i,j]=[j,i];[a,b]=[b,a]}CS={ba:cbot(a),bb:cbot(b),va:cver(a),vb:cver(b)};cFill(i,j)}\nconst cSides=()=>[cRuns(CS.ba,CS.va),cRuns(CS.bb,CS.vb)];\n/* 고른 버전에 맞는 검사를 다시 짝짓는다. 같이 돌린 시험지가 없으면 각자 가장 최근 검사를 두고 화면이 알려 준다 */\nfunction cPair(){const[xs,ys]=cSides(),p=cMatch(xs,ys)||[xs[0],ys.find(k=>k!==xs[0])??ys[0]];cFill(...p);CQ=0;compareDraw()}\nfunction cClear(){$("cJg").hidden=$("cTr").hidden=true;for(const s of["A","B"]){$("c"+s+"I").textContent="";$("c"+s+"M").hidden=$("c"+s+"W").hidden=true}}\nfunction cFill(i,j){const R=DATA.runs,one=CS.ba===CS.bb,no="같은 시험지로 검사한 적이 없어요",o=(v,l,on,why)=>`<option value="${esc(v)}"${v===on?" selected":""}${why?` disabled data-why="${why}"`:""}>${esc(l)}</option>`,name=(b,v)=>cvn(R[cRuns(b,v)[0]]),mine=cRuns(CS.ba,CS.va);\n CS.judge=one&&CS.va===CS.vb&&R[i].markerVersion!==R[j].markerVersion;\n const B=cBots(),can=B.map(b=>b===CS.ba||!!cWith(CS.ba,b)),V=cVers(CS.ba);\n $("cBot").innerHTML=B.map(b=>o(b,b,CS.ba)).join("");$("cBot2").innerHTML=B.map((b,k)=>o(b,b,CS.bb,can[k]?"":no)).join("");$("cBot2").dataset.foot=B.some((b,k)=>b!==CS.ba&&can[k])?"":"비교할 다른 봇이 아직 없어요.";\n $("cVA").innerHTML=(one?V.filter((v,n)=>n||v===CS.va):V).map(v=>o(v,name(CS.ba,v),CS.va)).join("");\n $("cVB").innerHTML=(one?cUp(CS.ba,CS.va):cVers(CS.bb)).map(v=>o(v,name(CS.bb,v),CS.vb,cMatch(mine,cRuns(CS.bb,v))?"":no)).join("")+(one&&mine.length>1?o(CS.va,name(CS.ba,CS.va)+(CS.judge?" (채점기만 다름)":" (다시 검사한 것)"),CS.vb):"");\n cSides().forEach((ks,n)=>{const s=n?"B":"A",k=n?j:i,b=$("c"+s+"M");$("c"+s).innerHTML=ks.map(q=>runOpt(q,true)).join("");$("c"+s).value=k;$("c"+s+"I").textContent=runText(R[k],true);b.hidden=ks.length<2;if(ks.length<2)$("c"+s+"W").hidden=true;b.setAttribute("aria-expanded",String(!$("c"+s+"W").hidden));b.textContent=$("c"+s+"W").hidden?`이 버전의 다른 검사 ${ks.length-1}개`:"접기"});\n $("cJg").hidden=!one||CS.judge||!cJudge(CS.ba);cTrend(j);runSync()}\n/* 버전별 정답률 꺾은선: 양쪽이 같은 봇일 때, 지금 비교하는 시험지 · 채점기로 돌린 가장 최근 검사만 잇는다. 점을 누르면 그 버전을 고른다 */\nfunction cTrend(j){const E=$("cTr"),r=DATA.runs[j],miss=[],P=[];E.hidden=true;if(CS.ba!==CS.bb)return;\n cVers(CS.ba).reverse().forEach(v=>{const k=cRuns(CS.ba,v,r.markerVersion).find(k=>csig(DATA.runs[k])===csig(r));if(k==null)miss.push(cvn(DATA.runs[cRuns(CS.ba,v)[0]]));else{const x=DATA.runs[k];P.push({v,l:cvn(x),p:Math.round(100*x.items.filter(y=>GOOD.has(y.verdict)).length/x.items.length)})}});\n if(P.length<3)return;E.hidden=false;\n /* 세로 폭은 적어도 30%p: 조금 달라진 것이 크게 보이지 않게 */\n const w=Math.max(54,Math.min(110,((E.clientWidth||900)-62)/(P.length-1))),hi=Math.max(...P.map(q=>q.p)),lo=Math.min(hi-30,...P.map(q=>q.p)),X=n=>30+n*w,Y=q=>22+(hi-q.p)/(hi-lo)*32,A=P.findIndex(q=>q.v===CS.va),B=P.findIndex(q=>q.v===CS.vb),cut=s=>s.length>8?s.slice(0,7)+"…":s;\n E.innerHTML=`<div class="ctrh"><span>버전별 정답률</span>${miss.length?`<span>이 시험지로 검사하지 않은 버전: ${esc(miss.join(", "))}</span>`:""}</div><div class="ctrs"><svg width="${X(P.length-1)+30}" height="80" role="group" aria-label="버전별 정답률">${P.slice(1).map((q,n)=>`<line x1="${X(n)}" y1="${Y(P[n])}" x2="${X(n+1)}" y2="${Y(q)}"${A>=0&&n>=A&&n<B?\' class="on"\':""}/>`).join("")}${P.map((q,n)=>{const on=n===A||n===B;return`<g role="button" tabindex="0" data-v="${esc(q.v)}" aria-pressed="${on}" aria-label="${esc(q.l)} 정답률 ${q.p}%"${on?\' class="on"\':""}><title>${esc(q.l)}</title><rect x="${X(n)-26}" y="1" width="52" height="78" rx="6"/><circle cx="${X(n)}" cy="${Y(q)}" r="${on?4.5:3.5}"/><text x="${X(n)}" y="${Y(q)-9}">${q.p}%</text><text x="${X(n)}" y="75">${esc(cut(q.l))}</text></g>`}).join("")}</svg></div>`;\n const s=E.lastChild;s.scrollLeft=Math.max(0,X(B)+40-s.clientWidth)}\n/* 이 시험지로 새 검사: 이전 쪽 검사와 같은 시험지를 골라 둔 새 검사 화면으로 간다. 검사는 사람이 시작한다 */\nfunction cNew(bot){const r=DATA.runs[+$("cA").value]||DATA.runs[0],id=new Map((r?r.items:[]).map(x=>[String(x.id),x.question])),S=qSets().find(s=>s.n===id.size&&s.rows.every(q=>id.has(String(q.id))&&(!id.get(String(q.id))||id.get(String(q.id))===(q.text||q.question))));\n location.hash="setup";if(S)qPut(S.path);const k=bot?DATA.setup.bots.findIndex(b=>b.name+" "+b.version===cver(bot)):-1;if(k>=0){$("sBot").selectedIndex=k;for(const n of["input","change"])$("sBot").dispatchEvent(new Event(n,{bubbles:true}))}\n $("sBotM").textContent=(S?"시험지는 골라 뒀어요. ":"그 검사에 쓴 시험지를 목록에서 찾지 못했어요. 시험지를 골라 주세요. ")+(k>=0?"확인하고 검사를 시작해 주세요.":"검사할 봇을 골라 주세요.")}\n',
)
rep(
    '/* 시험지가 달라 비교가 안 될 때 권할 짝: 그 봇의 버전끼리 → 같은 버전 다시 검사 → 다른 봇 */\nconst cmpPairs=()=>[cLast(CS.bot),cAgain(CS.bot),cOther(CS.bot),cFirst()].filter((p,k,A)=>p&&cmpJoin(DATA.runs[p[0]],DATA.runs[p[1]]).length&&A.findIndex(q=>q&&q+""===p+"")===k);\n',
    '/* 시험지가 달라 비교가 안 될 때 권할 짝: 그 봇의 버전끼리 → 같은 버전 다시 검사 → 다른 봇 */\nconst cmpPairs=()=>[cLast(CS.ba),cAgain(CS.ba),cOther(CS.ba),cFirst()].filter((p,k,A)=>p&&cHit(DATA.runs[p[0]],DATA.runs[p[1]])&&A.findIndex(q=>q&&q+""===p+"")===k);\n',
)
rep(
    ' if(runs.length<2){$("qgH").hidden=true;$("qsp").classList.add("no");CK=[];CS=null;A.dataset.n="";cShow();$("cBot").innerHTML=`<option>${esc(runs[0]?cbot(runs[0]):"아직 결과가 없어요")}</option>`;$("cVA").innerHTML=runs[0]?`<option>${esc(cvn(runs[0]))}</option>`:"<option>–</option>";$("cVB").innerHTML="<option>비교할 결과가 없어요</option>";runSync();',
    ' if(runs.length<2){$("qgH").hidden=true;$("qsp").classList.add("no");CK=[];CS=null;A.dataset.n="";cClear();const o=t=>`<option>${esc(t)}</option>`,r=runs[0];$("cBot").innerHTML=o(r?cbot(r):"아직 결과가 없어요");$("cVA").innerHTML=o(r?cvn(r):"–");$("cBot2").innerHTML=o("비교할 결과가 없어요");$("cVB").innerHTML=o("–");runSync();',
)
rep(
    '고른 두 검사는 시험지가 달라서 비교할 문항이 없어요. ${ps.length?"시험지가 같은 짝을 골라 보세요.":"같은 질문 파일로 검사를 한 번 더 돌리면 비교할 수 있어요."}</p>${ps.map',
    '두 쪽을 같은 시험지로 검사한 적이 없어서 비교할 질문이 없어요.${ps.length?" 비교할 수 있는 짝을 고르거나, 이전 쪽과 같은 시험지로 새로 검사해 보세요.":" 이전 쪽과 같은 시험지로 새로 검사하면 비교할 수 있어요."}</p><button type="button" class="tbtn" data-new>이 시험지로 새 검사</button>${ps.map',
)
rep(
    '$("qd").addEventListener("click",e=>{const b=e.target.closest("[data-a]");if(!b)return;',
    '$("qd").addEventListener("click",e=>{if(e.target.closest("[data-new]"))return cNew(DATA.runs[+$("cB").value]);const b=e.target.closest("[data-a]");if(!b)return;',
)
rep(
    '{const on=(id,f)=>$(id).addEventListener("change",e=>f(e.target.value));\n on("cBot",b=>{const p=CS.mode==="bot"?cOther(b):CS.mode==="judge"?cJudge(b):null,q=p||cLast(b)||cAgain(b)||cOther(b);if(q)cSet(...q);else{const k=cRuns(b);cSet(k[1]??k[0],k[0]);if(k.length<2)cSet(k[0],DATA.runs.findIndex((_,n)=>n!==k[0]))}CQ=0;compareDraw()});\n on("cVer",v=>{CS.va=CS.vb=v;const J=cJs(CS.bot,v);CS.ja=J[1];CS.jb=J[0];cPair()});\n on("cVA",v=>{if(CS.mode==="judge"){CS.ja=v;if(CS.jb===v)CS.jb=cJs(CS.bot,CS.va).find(x=>x!==v)}else{CS.va=v;if(CS.mode==="ver"&&CS.vb===v)CS.vb=cVers(CS.bot).find(x=>x!==v)??v}cPair()});\n on("cVB",v=>{CS[CS.mode==="judge"?"jb":"vb"]=v;cPair()});\n on("cBot2",b=>{CS.bot2=b;CS.vb=cVers(b).find(v=>cMatch(cRuns(CS.bot,CS.va),cRuns(b,v)))??cVers(b)[0];cPair()});\n',
    '{const on=(id,f)=>$(id).addEventListener("change",e=>f(e.target.value)),go=p=>{cSet(...p);CQ=0;compareDraw()};\n /* 이전 봇을 바꾸면 이후도 같은 봇으로 따라간다. 그 봇의 검사가 하나뿐이면 같은 시험지를 푼 다른 봇 */\n on("cBot",b=>go(cLast(b)||cAgain(b)||cOther(b)||[cRuns(b)[0],cRuns(b)[1]??DATA.runs.findIndex(r=>cbot(r)!==b)]));\n on("cBot2",b=>{if(b!==CS.ba)return go(cWith(CS.ba,b,CS.va));for(const v of cUp(b,CS.va)){const p=cMatch(cRuns(b,CS.va),cRuns(b,v));if(p)return go(p)}const p=cLast(b)||cAgain(b);if(p)go(p);else{CS.bb=b;CS.vb=cUp(b,CS.va)[0]??CS.va;cPair()}});\n /* 이전을 올려 순서가 뒤집히거나 시험지가 달라지면, 이후는 그다음 버전으로 */\n on("cVA",v=>{CS.va=v;if(CS.ba===CS.bb){const U=cUp(CS.ba,v),ok=w=>cMatch(cRuns(CS.ba,v),cRuns(CS.ba,w));if(!U.includes(CS.vb)||!ok(CS.vb))CS.vb=U.findLast(ok)??U.at(-1)??v}else{const p=cWith(CS.ba,CS.bb,v);if(p&&cver(DATA.runs[p[0]])===v&&!cMatch(...cSides()))CS.vb=cver(DATA.runs[p[1]])}cPair()});\n on("cVB",v=>{CS.vb=v;cPair()});$("cJg").addEventListener("click",()=>go(cJudge(CS.ba)));\n /* 그래프의 점: 고른 구간 밖이면 그쪽 끝을, 안이면 가까운 쪽을 옮긴다 (가운데면 이전) */\n const dot=e=>{const g=e.target.closest("[data-v]");if(!g)return;const V=cVers(CS.ba).reverse(),v=g.dataset.v,k=V.indexOf(v),a=V.indexOf(CS.va),b=V.indexOf(CS.vb);if(k===a||k===b)return;if(k>b||k>a&&b-k<k-a)CS.vb=v;else CS.va=v;cPair();[...$("cTr").querySelectorAll("[data-v]")].find(x=>x.dataset.v===v)?.focus({preventScroll:true})};\n $("cTr").addEventListener("click",dot);$("cTr").addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();dot(e)}});\n let cw=0;new ResizeObserver(()=>{const w=$("v-compare").clientWidth;if(w&&w!==cw){cw=w;if(CS)cTrend(+$("cB").value)}}).observe($("v-compare"));\n',
)
rep(
    ' document.querySelector(".cmode").addEventListener("click",e=>{const m=e.target.dataset.m;if(!m)return;const b=CS.bot;\n  if(m==="bot"){const p=cOther(b,cVers(b)[0])||cOther(b);if(p)cSet(...p);else{const o=cBots().find(x=>x!==b);cSet(cRuns(b)[0],cRuns(o)[0])}}else{const p=m==="judge"?cJudge(b):cLast(b)||cAgain(b);if(p)cSet(...p)}CQ=0;compareDraw()})}',
    "}",
)

rep(
    ".pickp [aria-disabled=true]{color:var(--dim)}.pickp [data-k] small{flex:none;",
    ".side2 .lb{justify-content:flex-start;align-items:center;gap:4px 12px}.pickp [aria-disabled=true]{color:var(--dim);flex-wrap:wrap;gap:0;padding-block:6px}.pickp [aria-disabled=true]>*{flex:1 1 100%}.pickp [data-k] small{",
)
rep(
    "/(hi-lo)*32,",
    "/(hi-lo)*40,",
)
rep(
    'height="80" role="group"',
    'height="88" role="group"',
)
rep(
    'width="52" height="78"',
    'width="52" height="86"',
)
rep(
    'y="75">',
    'y="83">',
)

# 비교: 정답률 그래프는 빼고 버전 목록 옆에 정답률만
rep(
    '<div class="ctr" id="cTr" hidden></div>',
    "",
)
rep(
    ".ctr[hidden],.cjg[hidden]",
    ".cjg[hidden]",
)
rep(
    ".ctr{margin:16px 0 0}.ctrh{display:flex;flex-wrap:wrap;gap:2px 14px;font-size:12.5px;color:var(--mute)}.ctrs{overflow-x:auto;overflow-y:hidden;margin-top:2px}.ctrs svg{display:block;font:12.5px var(--ff)}.ctrs line{stroke:var(--hair2);stroke-width:1.5}.ctrs line.on{stroke:var(--good);stroke-width:2}.ctrs text{fill:var(--mute);text-anchor:middle}.ctrs circle{fill:var(--bg);stroke:var(--dim);stroke-width:1.5}.ctrs g{cursor:pointer;outline:none}.ctrs rect{fill:transparent}.ctrs g:hover text{fill:var(--ink)}.ctrs g:hover circle{stroke:var(--ink)}.ctrs g:focus-visible rect{stroke:var(--lime);stroke-width:2}.ctrs g.on text{fill:var(--ink);font-weight:600}.ctrs g.on circle{fill:var(--good);stroke:var(--good)}",
    "",
)
rep(
    '/* 버전별 정답률 꺾은선: 양쪽이 같은 봇일 때, 지금 비교하는 시험지 · 채점기로 돌린 가장 최근 검사만 잇는다. 점을 누르면 그 버전을 고른다 */\nfunction cTrend(j){const E=$("cTr"),r=DATA.runs[j],miss=[],P=[];E.hidden=true;if(CS.ba!==CS.bb)return;\n cVers(CS.ba).reverse().forEach(v=>{const k=cRuns(CS.ba,v,r.markerVersion).find(k=>csig(DATA.runs[k])===csig(r));if(k==null)miss.push(cvn(DATA.runs[cRuns(CS.ba,v)[0]]));else{const x=DATA.runs[k];P.push({v,l:cvn(x),p:Math.round(100*x.items.filter(y=>GOOD.has(y.verdict)).length/x.items.length)})}});\n if(P.length<3)return;E.hidden=false;\n /* 세로 폭은 적어도 30%p: 조금 달라진 것이 크게 보이지 않게 */\n const w=Math.max(54,Math.min(110,((E.clientWidth||900)-62)/(P.length-1))),hi=Math.max(...P.map(q=>q.p)),lo=Math.min(hi-30,...P.map(q=>q.p)),X=n=>30+n*w,Y=q=>22+(hi-q.p)/(hi-lo)*40,A=P.findIndex(q=>q.v===CS.va),B=P.findIndex(q=>q.v===CS.vb),cut=s=>s.length>8?s.slice(0,7)+"…":s;\n E.innerHTML=`<div class="ctrh"><span>버전별 정답률</span>${miss.length?`<span>이 시험지로 검사하지 않은 버전: ${esc(miss.join(", "))}</span>`:""}</div><div class="ctrs"><svg width="${X(P.length-1)+30}" height="88" role="group" aria-label="버전별 정답률">${P.slice(1).map((q,n)=>`<line x1="${X(n)}" y1="${Y(P[n])}" x2="${X(n+1)}" y2="${Y(q)}"${A>=0&&n>=A&&n<B?\' class="on"\':""}/>`).join("")}${P.map((q,n)=>{const on=n===A||n===B;return`<g role="button" tabindex="0" data-v="${esc(q.v)}" aria-pressed="${on}" aria-label="${esc(q.l)} 정답률 ${q.p}%"${on?\' class="on"\':""}><title>${esc(q.l)}</title><rect x="${X(n)-26}" y="1" width="52" height="86" rx="6"/><circle cx="${X(n)}" cy="${Y(q)}" r="${on?4.5:3.5}"/><text x="${X(n)}" y="${Y(q)-9}">${q.p}%</text><text x="${X(n)}" y="83">${esc(cut(q.l))}</text></g>`}).join("")}</svg></div>`;\n const s=E.lastChild;s.scrollLeft=Math.max(0,X(B)+40-s.clientWidth)}\n',
    "",
)
rep(
    "cTrend(j);runSync()}\n",
    "runSync()}\n",
)
rep(
    '$("cJg").hidden=$("cTr").hidden=true;',
    '$("cJg").hidden=true;',
)
rep(
    ' /* 그래프의 점: 고른 구간 밖이면 그쪽 끝을, 안이면 가까운 쪽을 옮긴다 (가운데면 이전) */\n const dot=e=>{const g=e.target.closest("[data-v]");if(!g)return;const V=cVers(CS.ba).reverse(),v=g.dataset.v,k=V.indexOf(v),a=V.indexOf(CS.va),b=V.indexOf(CS.vb);if(k===a||k===b)return;if(k>b||k>a&&b-k<k-a)CS.vb=v;else CS.va=v;cPair();[...$("cTr").querySelectorAll("[data-v]")].find(x=>x.dataset.v===v)?.focus({preventScroll:true})};\n $("cTr").addEventListener("click",dot);$("cTr").addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();dot(e)}});\n let cw=0;new ResizeObserver(()=>{const w=$("v-compare").clientWidth;if(w&&w!==cw){cw=w;if(CS)cTrend(+$("cB").value)}}).observe($("v-compare"));\n',
    "",
)
rep(
    "/* 고른 버전에 맞는 검사를 다시",
    '/* 버전 목록 옆 정답률: 지금 비교하는 시험지 · 채점기로 돌린 가장 최근 검사. 없으면 비워 둔다 */\nconst cPct=(b,v,r)=>{const k=cRuns(b,v,r.markerVersion).find(k=>csig(DATA.runs[k])===csig(r)),x=k==null?null:DATA.runs[k].items;return x&&x.length?Math.round(100*x.filter(y=>GOOD.has(y.verdict)).length/x.length)+"%":""};\n/* 고른 버전에 맞는 검사를 다시',
)
rep(
    '${why?` disabled data-why="${why}"`:""}>',
    '${why?` disabled data-why="${why}"`:sub?` data-why="${sub}"`:""}>',
)
rep(
    "o=(v,l,on,why)=>",
    "o=(v,l,on,why,sub)=>",
)
rep(
    '.map(v=>o(v,name(CS.ba,v),CS.va)).join("")',
    '.map(v=>o(v,name(CS.ba,v),CS.va,"",cPct(CS.ba,v,R[i]))).join("")',
)
rep(
    'cMatch(mine,cRuns(CS.bb,v))?"":no)',
    'cMatch(mine,cRuns(CS.bb,v))?"":no,cPct(CS.bb,v,R[j]))',
)
rep(
    ":`<span>${changed[0]}만 바뀜 · <b>${sameJ?`${esc(botText(a))} → ${esc(botText(b))}`:`${judgeTag(a.markerVersion)} → ${judgeTag(b.markerVersion)}`}</b></span>`",
    ':`<span>${changed[0]}만 바뀜${sameJ?"":` · <b>${judgeTag(a.markerVersion)} → ${judgeTag(b.markerVersion)}</b>`}</span>`',
)

# 비교: 옛날 검사를 고르는 칸은 빼고 늘 가장 최근 검사끼리
rep(
    '<button type="button" class="lnk" id="cAM" aria-expanded="false" aria-controls="cAW"></button></p><div class="csw" id="cAW" hidden><span id="cAL" hidden>이전 검사</span><div class="botpick runpick"><select id="cA" hidden></select><button type="button" class="pickb" id="cAK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cAL cAT"><span id="cAT"></span></button><div class="pickp" id="cAP" hidden></div></div></div>',
    '</p><select id="cA" hidden></select>',
)
rep(
    '<button type="button" class="lnk" id="cBM" aria-expanded="false" aria-controls="cBW"></button></p><div class="csw" id="cBW" hidden><span id="cBL" hidden>이후 검사</span><div class="botpick runpick"><select id="cB" hidden></select><button type="button" class="pickb" id="cBK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="cBL cBT"><span id="cBT"></span></button><div class="pickp" id="cBP" hidden></div></div></div>',
    '</p><select id="cB" hidden></select>',
)
rep(
    ".csi,.csw{grid-column:1/-1}",
    ".csi{grid-column:1/-1}",
)
rep(
    'RP=["cBot","cVA","cBot2","cVB","cA","cB","dcRun"]',
    'RP=["cBot","cVA","cBot2","cVB","dcRun"]',
)
rep(
    'const cBar=["cBot","cVA","cBot2","cVB","cA","cB"];',
    'const cBar=["cBot","cVA","cBot2","cVB"];',
)
rep(
    "두 버전이 같은 시험지로 돌린 가장 최근 검사끼리 */\nlet CS",
    "두 버전이 같은 시험지로 돌린 가장 최근 검사끼리.\n   옛날 검사는 여기서 고르지 않는다 (검사 목록에서 본다) */\nlet CS",
)
rep(
    "const cRuns=(b,v,j)=>DATA.runs.map((_,k)=>k).filter(k=>{const r=DATA.runs[k];return cbot(r)===b&&(v==null||cver(r)===v)&&(j==null||r.markerVersion===j)});",
    "/* 최근 검사부터. 중간에 멈춘 검사(cut)는 끝까지 돌린 것 뒤로 보낸다 */\nconst cRuns=(b,v,j)=>DATA.runs.map((_,k)=>k).filter(k=>{const r=DATA.runs[k];return cbot(r)===b&&(v==null||cver(r)===v)&&(j==null||r.markerVersion===j)}).sort((x,y)=>!!DATA.runs[x].cut-!!DATA.runs[y].cut);",
)
rep(
    '$("c"+s+"I").textContent="";$("c"+s+"M").hidden=$("c"+s+"W").hidden=true}',
    '$("c"+s+"I").textContent=""}',
)
rep(
    "(one&&mine.length>1?o(CS.va,",
    "(one&&CS.va===CS.vb?o(CS.va,",
)
rep(
    ' cSides().forEach((ks,n)=>{const s=n?"B":"A",k=n?j:i,b=$("c"+s+"M");$("c"+s).innerHTML=ks.map(q=>runOpt(q,true)).join("");$("c"+s).value=k;$("c"+s+"I").textContent=runText(R[k],true);b.hidden=ks.length<2;if(ks.length<2)$("c"+s+"W").hidden=true;b.setAttribute("aria-expanded",String(!$("c"+s+"W").hidden));b.textContent=$("c"+s+"W").hidden?`이 버전의 다른 검사 ${ks.length-1}개`:"접기"});',
    ' [i,j].forEach((k,n)=>{const s=n?"B":"A";$("c"+s).innerHTML=runOpt(k,true);$("c"+s+"I").textContent=runText(R[k],true)});',
)
rep(
    ' /* 펼친 목록에서 검사를 직접 고르면, 다른 쪽은 시험지가 다를 때만 맞는 것으로 바꾼다 */\n const own=n=>v=>{let p=[+$("cA").value,+$("cB").value];const S=cSides();if(p[0]===p[1]||!cmpJoin(DATA.runs[p[0]],DATA.runs[p[1]]).length)p=(n?cMatch(S[0].filter(k=>k!==+v),[+v]):cMatch([+v],S[1].filter(k=>k!==+v)))||p;if(p[0]===p[1])p[1-n]=S[1-n].find(k=>k!==+v)??p[1-n];cFill(...p);CQ=0;compareDraw()};on("cA",own(0));on("cB",own(1));\n for(const s of["A","B"])$("c"+s+"M").addEventListener("click",()=>{$("c"+s+"W").hidden=!$("c"+s+"W").hidden;cFill(+$("cA").value,+$("cB").value)});\n',
    "",
)

# 검사 목록: 봇 고르기 · 같은 검사 묶기 · 20줄씩
rep(
    "#runsT tr>:is(:nth-child(6),:nth-child(7)):not([colspan]){text-align:center}",
    "#runsT .rn{white-space:normal;overflow-wrap:anywhere}#runsT .rn .lnk{margin-left:12px;white-space:nowrap}#runsT .rn small{color:var(--mute);font-size:12.5px}#runsT .sub .rn{padding-left:22px;color:var(--mute)}#runsT.nolb .lb0{display:none}.st.cut{color:var(--mute)}.rbotw{display:flex;align-items:center;gap:10px;margin-top:18px;font-size:13px;color:var(--mute)}.rbotw[hidden]{display:none}.rbotw .botpick{flex:0 1 280px}.rmore{margin:14px 0 0}.rmore[hidden]{display:none}.ask ul{max-height:min(320px,45vh);overflow:auto}#rAskL li{padding:3px 0}",
)
rep(
    '<div class="rel"><i class="rbar" id="runBar"',
    '<div class="rbotw" id="rBotW" hidden><span id="rBotL">봇</span><div class="botpick runpick"><select id="rBot" hidden></select><button type="button" class="pickb" id="rBotK" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="rBotL rBotT"><span id="rBotT"></span></button><div class="pickp" id="rBotP" hidden></div></div></div>\n      <div class="rel"><i class="rbar" id="runBar"',
)
rep(
    '<th>검사</th><th>봇</th><th>채점기</th><th>상태</th><th class="r">재현율 · 정밀도</th><th class="r">틀림</th><th class="r">파일 시각</th>',
    '<th>검사</th><th>채점기</th><th>상태</th><th class="r">질문</th><th class="r">정답률</th><th class="r lb0">재현율 · 정밀도</th>',
)
rep(
    '<tbody id="runs"></tbody></table></div>',
    '<tbody id="runs"></tbody></table></div>\n      <p class="rmore" id="rAdd" hidden><button type="button" class="tbtn"></button></p>',
)
rep(
    '<div><b id="cRec">',
    '<div class="lbt"><b id="cRec">',
)
rep(
    '<div><b id="cPre">',
    '<div class="lbt"><b id="cPre">',
)
rep(
    '<ul class="mono" id="rAskL"></ul>',
    '<ul id="rAskL"></ul>',
)
rep(
    "function runsTable(){const rs=DATA.runs,last=rs[0],L0=last&&last.labels;",
    '/* 검사 목록: 같은 봇 · 버전 · 시험지 · 채점기로 여러 번 돌린 것은 최근 한 줄로 묶고, 20줄씩 보여 준다.\n   RL = 고른 봇 · 보여 줄 줄 수 · 펼친 묶음, RPK = 체크한 검사 (화면에 보이는 줄만 남긴다) */\nconst RL={bot:"",n:20,open:new Set()},RPK=new Set();\nconst rKey=r=>[cbot(r),cver(r),r.markerVersion,csig(r)].join("\\u0001"),rName=r=>(r.botVersions.length>2?r.botVersions[0]+` 외 ${r.botVersions.length-1}개`:botText(r)),rPct=r=>r.items.length?Math.round(100*r.items.filter(x=>GOOD.has(x.verdict)).length/r.items.length)+"%":"–";\nconst rTitle=r=>[rName(r),runWhen(r)].filter(Boolean).join(" · ");\nfunction rGroups(){const G=new Map();DATA.runs.forEach((r,k)=>{if(RL.bot&&cbot(r)!==RL.bot)return;const g=rKey(r);G.has(g)?G.get(g).push(k):G.set(g,[k])});return[...G]}\nfunction rBots(){const B=[...new Set(DATA.runs.map(cbot))];if(!B.includes(RL.bot))RL.bot="";$("rBotW").hidden=B.length<2;$("rBot").innerHTML=[["","전체 봇",DATA.runs.length],...B.map(b=>[b,b,DATA.runs.filter(r=>cbot(r)===b).length])].map(([v,l,n])=>`<option value="${esc(v)}"${v===RL.bot?" selected":""} data-why="${n}개">${esc(l)}</option>`).join("");runSync()}\nfunction runsTable(){const rs=DATA.runs,last=rs[0],L0=last&&last.labels,lab=rs.some(r=>r.labels&&r.labels.n);\n $("runsT").classList.toggle("nolb",!lab);document.querySelectorAll("#v-checks .lbt").forEach(e=>e.hidden=!lab);$("rAdd").hidden=true;rBots();',
)
rep(
    '<td colspan="9">아직 검사가',
    '<td colspan="8">아직 검사가',
)
rep(
    ' $("runs").innerHTML=rs.map((r,k)=>{const s=r.summary,L=r.labels;return`<tr class="${k===RUN?"cur":""}" data-k="${k}"><td class="ckc"><input type="checkbox" aria-label="${esc(r.name)} 고르기"></td><td class="mono">${esc(r.name)}</td><td>${esc(r.bots.join(", "))}</td><td>${judgeTag(r.markerVersion)}</td><td><span class="st ok">완료</span></td><td class="r">${L&&L.n?pctx(L.recall)+" · "+pctx(L.precision):"–"}</td><td class="r mono">${s.wrong+s.partial} / ${s.n}</td><td class="r" style="color:var(--mute)">${esc(r.modified||"")}</td><td class="r"><button type="button" class="go" aria-label="${esc(r.name)} 결과 보기">결과 보기 →</button></td></tr>`}).join("")}\n',
    ' const G=rGroups(),row=(k,g,more)=>{const r=rs[k],L=r.labels,on=RL.open.has(g),nm=esc(rTitle(r));return`<tr class="${[k===RUN&&"cur",more==null&&"sub"].filter(Boolean).join(" ")}" data-k="${k}"><td class="ckc"><input type="checkbox" aria-label="${nm} 고르기"${RPK.has(r)?" checked":""}></td><td class="rn" title="${esc(r.name)}">${nm}${more?`<button type="button" class="lnk" data-g="${esc(g)}" aria-expanded="${on}">${on?"접기":`이전 검사 ${more}개`}</button>`:""}</td><td>${judgeTag(r.markerVersion)}</td><td>${r.cut?\'<span class="st cut">중간에 멈춤</span>\':\'<span class="st ok">완료</span>\'}</td><td class="r">${r.items.length}개</td><td class="r">${rPct(r)}</td><td class="r lb0">${L&&L.n?pctx(L.recall)+" · "+pctx(L.precision):"–"}</td><td class="r"><button type="button" class="go" aria-label="${nm} 결과 보기">결과 보기 →</button></td></tr>`};\n const V=G.slice(0,RL.n),seen=new Set(V.flatMap(([g,ks])=>RL.open.has(g)?ks:ks.slice(0,1)).map(k=>rs[k]));for(const r of RPK)if(!seen.has(r))RPK.delete(r);\n $("runs").innerHTML=V.map(([g,ks])=>row(ks[0],g,ks.length-1)+(RL.open.has(g)?ks.slice(1).map(k=>row(k,g)).join(""):"")).join("");\n const left=G.length-V.length;$("rAdd").hidden=left<1;$("rAdd").firstChild.textContent=`더 보기 (${left}줄 남음)`}\nconst rDraw=()=>{runsTable();rSel();runBar()};\n$("rBot").addEventListener("change",e=>{RL.bot=e.target.value;RL.n=20;rDraw()});$("rAdd").firstChild.addEventListener("click",()=>{RL.n+=20;rDraw()});\n',
)
rep(
    'const rPick=()=>[...document.querySelectorAll("#runs .ckc input")].map((c,i)=>c.checked?i:-1).filter(i=>i>=0);',
    'const rPick=()=>DATA.runs.map((r,i)=>RPK.has(r)?i:-1).filter(i=>i>=0),rShown=()=>[...document.querySelectorAll("#runs tr[data-k]")];',
)
rep(
    "a.checked=n>0&&n===DATA.runs.length;",
    "a.checked=n>0&&n===rShown().length;",
)
rep(
    '$("rAll").addEventListener("change",e=>{document.querySelectorAll("#runs .ckc input").forEach(c=>c.checked=e.target.checked);rSel()});$("runs").addEventListener("change",rSel);',
    'const rMark=(tr,on)=>{const r=DATA.runs[+tr.dataset.k];tr.querySelector(".ckc input").checked=on;on?RPK.add(r):RPK.delete(r)};\n$("rAll").addEventListener("change",e=>{rShown().forEach(tr=>rMark(tr,e.target.checked));rSel()});$("runs").addEventListener("change",e=>{rMark(e.target.closest("tr"),e.target.checked);rSel()});',
)
rep(
    '$("rDel").addEventListener("click",()=>{const n=rPick().map(i=>DATA.runs[i].name);if(rBusy||!n.length)return;$("rAskT").textContent=`검사 ${n.length}개를 정말 삭제할까요?`;$("rAskL").replaceChildren(...n.slice(0,5).concat(n.length>5?[`외 ${n.length-5}개`]:[]).map(x=>Object.assign(document.createElement("li"),{textContent:x})));$("rAsk").showModal()});',
    '/* 지울 검사를 한 줄씩 모두 적는다. 접혀서 안 보이는 이전 검사는 지우지 않고, 그렇다고 알려 준다 */\n$("rDel").addEventListener("click",()=>{const P=rPick().map(i=>DATA.runs[i]);if(rBusy||!P.length)return;const rest=rGroups().filter(([g,ks])=>!RL.open.has(g)&&RPK.has(DATA.runs[ks[0]])).reduce((n,[,ks])=>n+ks.length-1,0);$("rAskT").textContent=`검사 ${P.length}개를 정말 삭제할까요?`;$("rAskL").replaceChildren(...P.map(r=>Object.assign(document.createElement("li"),{textContent:`${rTitle(r)} · 질문 ${r.items.length}개 · 정답률 ${rPct(r)}`,title:r.name})));$("rAskK").hidden=!rest;$("rAskK").textContent=`접혀 있는 이전 검사 ${rest}개는 지우지 않아요.`;$("rAsk").showModal()});',
)
rep(
    '<ul id="rAskL"></ul>',
    '<ul id="rAskL"></ul><p id="rAskK" hidden></p>',
)
rep(
    'const tr=e.target.closest("tr[data-k]");if(!tr||dragged(e)',
    'const o=e.target.closest("[data-g]");if(o){const g=o.dataset.g;RL.open.has(g)?RL.open.delete(g):RL.open.add(g);rDraw();[...document.querySelectorAll("#runs [data-g]")].find(b=>b.dataset.g===g)?.focus();return}\n const tr=e.target.closest("tr[data-k]");if(!tr||dragged(e)',
)
rep(
    "function runText(r,short){const p=",
    "function runWhen(r){const p=",
)
rep(
    ',[d,h]=String(r.modified||"").split(" "),n=r.items.length;\n const when=d&&h?(d===day(0)?"오늘":d===day(1)?"어제":d)+" "+h:"";\n return[',
    ',[d,h]=String(r.modified||"").split(" ");\n return d&&h?(d===day(0)?"오늘":d===day(1)?"어제":d)+" "+h:""}\nfunction runText(r,short){const n=r.items.length,when=runWhen(r);\n return[',
)
rep(
    'RP=["cBot","cVA","cBot2","cVB","dcRun"]',
    'RP=["cBot","cVA","cBot2","cVB","dcRun","rBot"]',
)

# 검사 목록 맨 위: 사람 채점이 없으면 최근 검사 정답률
rep(
    '<div class="lbt"><b id="cRec">',
    '<div id="cOkW" hidden><b id="cOk">–</b><span>최근 검사 정답률</span></div><div class="lbt"><b id="cRec">',
)
rep(
    'e.hidden=!lab);$("rAdd")',
    'e.hidden=!lab);$("cOkW").hidden=lab;$("cOk").textContent=last?rPct(last):"–";$("cOkW").title=last?rTitle(last):"";$("rAdd")',
)

rep(
    'addEventListener("resize",runBar);',
    'addEventListener("resize",runBar);new ResizeObserver(runBar).observe($("runsT"));',
)

# 어두운 화면의 형광펜
rep(
    ":root:not([data-theme=light]) mark.mk{color:#f1f1ec;border-radius:0;padding:1px 0}:root:not([data-theme=light]) :is(mark.mk.miss,mark.mk.wrong){background:linear-gradient(transparent 70%,#e5304c 70%)}:root:not([data-theme=light]) :is(mark.mk.extra){background:linear-gradient(transparent 70%,#b08400 70%)}:root:not([data-theme=light]) :is(mark.mk.hit,mark.mk.right){background:linear-gradient(transparent 70%,#0f9f57 70%)}",
    '/* 어두운 화면: 진짜 형광펜처럼 글자 전체를 칠하고 글자는 검정. 로고의 연두는 "맞음"처럼 보여서 쓰지 않는다 */\n:root:not([data-theme=light]) mark.mk{color:#111;font-weight:600;border-radius:2px;padding:1px 3px;-webkit-box-decoration-break:clone;box-decoration-break:clone}:root:not([data-theme=light]) :is(mark.mk.miss,mark.mk.wrong){background:#ff8fb1}:root:not([data-theme=light]) mark.mk.extra{background:#ffe94a}:root:not([data-theme=light]) :is(mark.mk.hit,mark.mk.right){background:#6fe3b0}:root[data-theme=light] .ndk,:root:not([data-theme=light]) .nlt{display:none}',
)
rep(
    '<mark class="mk ${c}">${esc(n)}</mark> ${esc(t)}</span>`).join("")+(r.legend.note',
    '<mark class="mk ${c}">${c==="miss"?`<span class="nlt">${esc(n)}</span><span class="ndk">분홍</span>`:esc(n)}</mark> ${esc(t)}</span>`).join("")+(r.legend.note',
)

rep(
    "const tot=rs.reduce((a,r)=>a+(r.summary.costTotalUsd||0),0);",
    '/* 금액을 아는 검사가 하나도 없으면 $0이 아니라 "–" */\n const cs=rs.map(r=>r.summary.costTotalUsd).filter(x=>x!=null),tot=cs.length?cs.reduce((a,x)=>a+x,0):null;',
)

rep(
    '/* 어두운 화면: 진짜 형광펜처럼 글자 전체를 칠하고 글자는 검정. 로고의 연두는 "맞음"처럼 보여서 쓰지 않는다 */\n:root:not([data-theme=light]) mark.mk{color:#111;font-weight:600;border-radius:2px;padding:1px 3px;-webkit-box-decoration-break:clone;box-decoration-break:clone}:root:not([data-theme=light]) :is(mark.mk.miss,mark.mk.wrong){background:#ff8fb1}:root:not([data-theme=light]) mark.mk.extra{background:#ffe94a}:root:not([data-theme=light]) :is(mark.mk.hit,mark.mk.right){background:#6fe3b0}',
    "/* 어두운 화면: 글자 아래쪽에 깔리는 형광 줄. 정답 쪽은 분홍, 봇 답 쪽은 노랑 */\n:root:not([data-theme=light]) mark.mk{color:#f1f1ec;border-radius:0;padding:1px 0}:root:not([data-theme=light]) :is(mark.mk.miss,mark.mk.wrong){background:linear-gradient(transparent 70%,#ff4f93 70%)}:root:not([data-theme=light]) :is(mark.mk.extra){background:linear-gradient(transparent 70%,#e6cf00 70%)}:root:not([data-theme=light]) :is(mark.mk.hit,mark.mk.right){background:linear-gradient(transparent 70%,#0f9f57 70%)}",
)

# 어두운 테마 둘: Darcula는 형광, Dark+는 차분한 초록
rep(
    "--hair2:#40443e;--good:#5fc98f;\n--lime:#c6f432;",
    "--hair2:#40443e;--good:#c6f432;\n--lime:#c6f432;--lrgb:198,244,50;--mky:#e6cf00;--mkp:#ff4f93;",
)
rep(
    ":root[data-theme=darkplus]{--bg:#1e1e1e;",
    ":root[data-theme=darkplus]{--lime:#5fc98f;--good:#5fc98f;--lrgb:95,201,143;--mky:#d6c267;--mkp:#dc7f9f;--bg:#1e1e1e;",
)
t = t.replace("rgba(198,244,50,", "rgba(var(--lrgb),")
t = t.replace("accent-color:#c6f432", "accent-color:rgb(var(--lrgb))")
rep(
    "#e6cf00 70%",
    "var(--mky) 70%",
)
rep(
    "#ff4f93 70%",
    "var(--mkp) 70%",
)

# Dark+는 크림색, 초록은 상태 글씨와 로고에만. 정답 쪽 줄은 빨강
rep(
    ":root[data-theme=darkplus]{--lime:#5fc98f;--good:#5fc98f;--lrgb:95,201,143;--mky:#d6c267;--mkp:#dc7f9f;",
    ":root[data-theme=darkplus]{--lime:#e8e4d9;--good:#5fc98f;--logo:#5fc98f;--bar:#e8e4d9;--knob:#1a1a1a;--lrgb:232,228,217;--mky:#d6c267;--mkp:#d25f5a;",
)
rep(
    "--mky:#e6cf00;--mkp:#ff4f93;",
    "--mky:#e6cf00;--mkp:#ff3b3b;--bar:var(--good);--logo:var(--lime);--knob:#fff;",
)
t = t.replace('<path fill="var(--lime)"', '<path fill="var(--logo)"')
rep(
    ".rbar{position:absolute;left:0;top:0;width:2px;background:var(--good)",
    ".rbar{position:absolute;left:0;top:0;width:2px;background:var(--bar)",
)
t = t.replace(
    "box-shadow:inset 3px 0 0 var(--good)", "box-shadow:inset 3px 0 0 var(--bar)"
)
t = t.replace("accent-color:var(--good)", "accent-color:var(--bar)")
rep(
    ".sw input:checked+i{background:var(--good)}",
    ".sw input:checked+i{background:var(--bar)}.sw input:checked+i::after{background:var(--knob)}",
)
rep(
    "정답 쪽은 분홍, 봇 답 쪽은 노랑",
    "정답 쪽은 빨강, 봇 답 쪽은 노랑",
)
rep(
    '${c==="miss"?`<span class="nlt">${esc(n)}</span><span class="ndk">분홍</span>`:esc(n)}',
    "${esc(n)}",
)
rep(
    ":root[data-theme=light] .ndk,:root:not([data-theme=light]) .nlt{display:none}",
    "",
)

rep(
    "--mkp:#ff3b3b;",
    "--mkp:#ff3b3b;--mkg:#b2de1c;",
)
rep(
    "--mkp:#d25f5a;",
    "--mkp:#d25f5a;--mkg:#0f9f57;",
)
rep(
    "#0f9f57 70%",
    "var(--mkg) 70%",
)
rep(
    ".req{font-style:normal;color:var(--red)}",
    ".req{font-style:normal;font-weight:600;color:var(--red)}",
)

rep(
    "--mkp:#ff3b3b;--mkg:#b2de1c;",
    "--mkp:#ff3b3b;",
)
rep(
    "--mkp:#d25f5a;--mkg:#0f9f57;",
    "--mkp:#d25f5a;--mkg:rgba(15,159,87,.6);",
)
rep(
    ":root{--mkr:rgba(229,48,76,.6);--mkg:rgba(15,159,87,.6)}",
    ":root{--mkr:rgba(229,48,76,.6);--mkg:#b2de1c}",
)

out.write_text(t, encoding="utf-8")
print("ok", len(src), "→", len(t))
