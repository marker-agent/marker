"""디자인 시안(개발자 화면 ko.html) → agent/ui/app.html (#213).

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
    '<div class="mini"><div><b>4</b><span>실행한 검사</span></div><div><b id="cAvg">–</b><span>최근 근거 일치율</span></div><div><b>83%</b><span>최고 기록 · korag v2</span></div><div><b class="mono" style="font-size:24px">$0.024</b><span>이번 주 비용</span></div></div>',
    '<div class="mini"><div><b id="cN">–</b><span>읽은 검사</span></div><div><b id="cRec">–</b><span>최근 재현율 · 사람 라벨</span></div><div><b id="cPre">–</b><span>최근 정밀도 · 사람 라벨</span></div><div><b class="mono" style="font-size:24px" id="cCost">–</b><span>비용 합계</span></div></div>',
)
rep(
    '<th>검사</th><th>봇</th><th>질문 세트</th><th>채점</th><th>상태</th><th class="r">근거 일치</th><th class="r">틀림</th><th class="r">시작</th>',
    '<th>검사</th><th>봇</th><th>답 파일</th><th>채점</th><th>상태</th><th class="r">재현율 · 정밀도</th><th class="r">틀림</th><th class="r">파일 시각</th>',
)
rep(
    '<p class="note">줄을 누르면 결과가 열려요. 지어낸 예시 데이터예요.</p>',
    '<p class="note">줄을 누르면 결과가 열려요. 판정 파일 하나가 검사 하나예요.</p>',
)

# ── 결과 화면 머리 · 설정 · 숫자
rep(
    '<div class="ph1"><div><h1>결과 · r-1205-v1</h1><p><span id="rDone">–</span> 완료. 모든 판정에 근거 문서 쪽수가 붙어 있어요.</p></div><div class="acts"><button class="tbtn" type="button">JSON 내보내기</button><a class="btn" href="#compare">r-1204-v1과 비교</a></div></div>',
    '<div class="ph1"><div><h1 id="rT">결과</h1><p id="rDone">–</p></div><div class="acts"><button class="tbtn" type="button" disabled title="아직 연결 안 됨">JSON 내보내기</button></div></div>',
)
rep_re(
    r'<dl class="setup">\s*<div><dt>봇</dt><dd>v1-finance.*?</dl>',
    '<dl class="setup" id="rSetup"></dl>',
)
rep_re(
    r'<section class="nums" aria-label="Result summary">.*?</section>',
    """<section class="nums six" aria-label="Result summary">
        <div class="w"><b id="rWrong">–</b><span>오답 · contradiction · hallucination · missed</span></div>
        <div><b id="rPart">–</b><span>부분 (재현율 · 정밀도에서는 틀림)</span></div>
        <div><b id="rEsc">–</b><span>LLM으로 넘김</span></div>
        <div><b id="rFail">–</b><span>채점 실패</span></div>
        <div><b id="rSec">–</b><span>답 하나당 채점 시간</span></div>
        <div><b id="rCost">–</b><span>답 하나당 비용</span></div>
      </section>""",
)
rep(
    '<div class="lh"><span>ID</span><span>질문</span><span>판정</span><span>근거 일치</span><span>채점</span></div><div class="rows" id="rowsR"',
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
rep('const JK={rule:"규칙",llm:"LLM"};', 'const JK={rule:"규칙",llm:"LLM",jev:"Jev"};')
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
    '`<p class="ev none">${TT({en:"No passage. This is a trap question: the right answer is to say it isn\'t covered.",ko:"근거 문단 없음. 함정 질문이라 약관에 없다고 답해야 맞아요."})}</p>`',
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
function card(){const r=DATA.runs[RUN],L=r.labels,el=$("rCard"),v=esc(r.markerVersion);
 const head=`<div class="phd"><h2>이 채점을 내 봇에 믿어도 될까요?</h2><span class="mono" style="font-size:12px;color:var(--mute)">${esc(DATA.labelsFile||"라벨 없음")}${L&&L.n?" · "+L.n+"줄":""}</span></div>`;
 if(!L||!L.n){el.innerHTML=head+`<p class="note">${L?"이 검사와 짝이 맞는 라벨이 없어요.":"사람 라벨 파일이 없어서 카드가 비어 있어요. --labels labels.csv를 주면 채점기와 사람 라벨을 비교해요."}</p>`;return}
 const c=L.confusion,ok=(x,f)=>x==null?"":x>=f?`<span>기준 ${Math.round(f*100)}% ✓</span>`:`<span class="flag">기준 ${Math.round(f*100)}%에 못 미침</span>`;
 const others=DATA.runs.filter(x=>x.labels&&x.labels.n);const two=others.length>1?others.map(x=>`${esc(x.name)} ${x.labels.recall_of}`).join(" · "):"";
 const twoP=others.length>1?others.map(x=>`${esc(x.name)} ${x.labels.precision_of}`).join(" · "):"";
 const ex=Object.entries(L.excluded||{}).map(([k,n])=>`${esc(k)} ${n}`).join(", ");
 el.innerHTML=head+`<table class="cm"><thead><tr><th></th><th>${v}: 틀림</th><th>${v}: 안 틀림</th></tr></thead>
 <tbody><tr><th>사람: 틀림 · 부분</th><td class="hit">${c.TP}<small>잡음</small></td><td class="miss">${c.FN}<small>놓침</small></td></tr><tr><th>사람: 맞음</th><td class="miss">${c.FP}<small>오탐</small></td><td class="hit">${c.TN}<small>통과</small></td></tr></tbody></table>
 <div class="rp"><div><b>${pctx(L.recall)}</b><span>재현율 · 사람이 틀렸다고 한 답 중 잡은 비율 (${esc(L.recall_of)})</span>${ok(L.recall,L.floor.recall)}<span class="runs2">${two?"검사별: "+two:""}</span></div>
 <div><b>${pctx(L.precision)}</b><span>정밀도 · 채점이 틀렸다고 한 것 중 진짜 틀린 비율 (${esc(L.precision_of)})</span>${ok(L.precision,L.floor.precision)}<span class="runs2">${twoP?"검사별: "+twoP:""}</span></div></div>
 <p class="note">직접 라벨을 단 답으로 계산해요. 여기서는 부분도 틀림으로 셉니다. 전부 틀림으로 찍으면 정밀도 ${pctx(L.all_wrong_precision)}.${ex?" 계산에서 뺀 줄: "+ex+".":""}</p>`}
function results(){const r=DATA.runs[RUN],s=r.summary,st=r.setup;
 $("rT").textContent="결과 · "+r.name;
 $("rDone").textContent=`${r.file} · 답 ${s.n}개 · ${r.modified||""}`;
 $("rSetup").innerHTML=`<div><dt>봇</dt><dd>${esc(r.bots.join(", "))}</dd></div>
  <div><dt>채점</dt><dd>${esc(r.markerVersion)} <small>${esc(st.prompt||"")}${st.grep?" · "+esc(st.grep):""}</small></dd></div>
  <div><dt>LLM</dt><dd>${esc(st.model||"–")} <small>${st.reasoning_effort?"effort "+esc(st.reasoning_effort):""}</small>${st.mixed?'<span class="flag">설정이 섞임</span>':""}</dd></div>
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
    '(key==="live"||key==="results"?" · r-1205-v1":"")',
    '(key==="results"?" · "+DATA.runs[RUN].name:"")',
)
rep(
    'if(key==="results")results();if(key==="questions"&&window.drawQS)drawQS();if(key==="docs"&&window.drawDocs)drawDocs();if(key==="compare")compare();if(key==="live")L.render()}',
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
    '<p>봇 · 질문 · 채점 방식을 골라요. 아래 <span class="mono">marker run</span> 명령과 똑같이 돌아요.</p>',
)
rep_re(
    r'<form class="form" id="setf">.*?</form>',
    """<form class="form" id="setf">
        <fieldset><legend><span>봇</span><span class="mono" id="sBotF"></span></legend>
          <label>봇 파일<select id="sBot"></select></label>
          <label>연결 방식<select disabled><option>http · REST API</option></select></label>
          <label>응답 대기<input id="sWait" readonly></label>
          <label class="wide">엔드포인트<input class="mono" id="sUrl" readonly></label>
          <label class="wide"><span>헤더 <small>(값은 안 보여요)</small></span><input class="mono" id="sHead" readonly></label>
        </fieldset>
        <fieldset><legend><span>질문</span></legend>
          <div class="fld wide"><label for="sQ">질문 파일 <small>(JSONL · CSV, 한 줄에 질문 + 정답)</small></label><div class="qbox"><input class="mono" id="sQ" spellcheck="false" autocomplete="off" aria-describedby="sQh"><span class="qg mono" id="sQg" aria-hidden="true"></span><button type="button" class="qdir" id="sPick" title="파일 찾기" aria-label="파일 찾기"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg></button></div><small class="bad" id="sQh" role="status"></small></div>
          <label>질문 개수<select id="sLim"></select></label>
          <p class="note wide">문서에서 질문 자동 생성 · 저장한 세트는 준비 중이에요.</p>
        </fieldset>
        <fieldset><legend><span>채점</span></legend>
          <label>채점 방식<select id="sJudge"></select></label>
          <div class="fld">LLM<div class="keyrow"><span id="sModel"></span></div></div>
          <div class="fld">LLM 키<div class="keyrow" id="sKey"></div></div>
          <p class="note wide">문서 근거로 채점하는 m3는 준비 중이에요. 지금은 질문 파일의 정답 기준으로 채점해요.</p>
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
    '$("cfS").textContent=L({en:"4 pages · scanned",ko:"4쪽 · 스캔본"});$("cfB").textContent=L({en:"Read failed · OCR needed",ko:"읽기 실패 · OCR 필요"});',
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
rep(
    '<select id="cA"><option>r-1204-v1</option><option>r-1203-korag-v1</option></select><span>→ 이후</span><select id="cB"><option>r-1205-v1</option></select>',
    '<select id="cA"></select><span>→ 이후</span><select id="cB"></select>',
)
rep_re(
    r'function compare\(\)\{.*?\n\$\("dt"\)\.addEventListener\("click",e=>\{if\(e\.target\.id!=="rj"\)[^\n]*\n',
    """/* ---- 비교 (#243): 이전 · 이후 결과를 문항 번호로 짝짓는다. 공정한 비교는 봇이나 채점 중 하나만 바뀐 것 ---- */
let CQ=0;
const ctag=v=>v?vtag(v):'<span class="tag v-none"><b class="bk">판정 실패</b></span>';
function compareView(){const runs=DATA&&DATA.runs||[],A=$("cA"),B=$("cB");
 if(runs.length<2){$("fair").innerHTML='<span class="bad">비교하려면 결과가 2개 이상 있어야 해요. 새 검사를 한 번 더 돌려 주세요.</span>';$("dt").innerHTML="";$("qg").innerHTML="";$("qd").innerHTML="";return}
 if(A.options.length!==runs.length){const o=runs.map((r,k)=>`<option value="${k}">${esc(r.name)} · ${esc(r.markerVersion)}</option>`).join("");A.innerHTML=o;B.innerHTML=o;B.value="0";A.value="1"}
 compareDraw()}
function compareDraw(){const runs=DATA.runs,a=runs[+$("cA").value],b=runs[+$("cB").value];
 const ma=new Map(a.items.map(x=>[String(x.id),x])),pairs=b.items.filter(x=>ma.has(String(x.id))).map(x=>[ma.get(String(x.id)),x]);
 const same=pairs.length,sameQ=same===a.items.length&&same===b.items.length,sameJ=a.markerVersion===b.markerVersion,sameBot=a.bots.join()===b.bots.join();
 const changed=[!sameBot&&"봇",!sameJ&&"채점"].filter(Boolean);
 $("fair").innerHTML=`<span>질문 <b>${sameQ?"같음":"겹치는 문항 "+same+"개"}</b>${sameQ?" ✓":""}</span><span>채점 <b>${esc(a.markerVersion)} ${sameJ?"=":"→"} ${esc(b.markerVersion)}</b>${sameJ?" ✓":""}</span><span>봇 <b>${esc(a.bots.join(", "))} ${sameBot?"=":"→"} ${esc(b.bots.join(", "))}</b>${sameBot?" ✓":""}</span>`
  +(a===b?'<span class="bad">같은 결과를 골랐어요</span>':changed.length>1?'<span class="bad">봇과 채점이 둘 다 바뀌어서 무엇 때문에 달라졌는지 알 수 없어요. 하나만 바꿔서 다시 돌려 주세요.</span>':changed.length?`<span>바뀐 것 <b>${changed[0]}만</b></span>`:"");
 if(!same){$("dt").innerHTML="";$("qg").innerHTML="";$("qd").innerHTML='<p class="why">겹치는 문항이 없어요. 같은 질문 파일로 돌린 결과를 골라 주세요.</p>';return}
 const pa=pairs.map(p=>p[0]),pb=pairs.map(p=>p[1]),cnt=(xs,f)=>xs.filter(f).length,pct=xs=>Math.round(100*cnt(xs,x=>GOOD.has(x.verdict))/xs.length);
 const types=[...new Set(pb.map(x=>x.type).filter(Boolean))];
 const rows=[["정답률",pct(pa),pct(pb),1,"%"],["틀림 (모른다고 함 포함)",cnt(pa,x=>BAD.has(x.verdict)),cnt(pb,x=>BAD.has(x.verdict)),-1,""],["부분",cnt(pa,x=>x.verdict==="partial"),cnt(pb,x=>x.verdict==="partial"),-1,""],["판정 실패",cnt(pa,x=>!x.verdict),cnt(pb,x=>!x.verdict),-1,""],
  ...types.map(t=>[(TYK[t]||t)+" · 틀림",cnt(pa,x=>x.type===t&&BAD.has(x.verdict)),cnt(pb,x=>x.type===t&&BAD.has(x.verdict)),-1,""])];
 $("dt").innerHTML=`<thead><tr><th>지표 · 겹치는 ${same}문항</th><th class="r">${esc(a.name)}</th><th class="r">${esc(b.name)}</th><th class="r">변화</th></tr></thead><tbody>${rows.map(([l,x,y,dir,u])=>{const d=y-x,good=d*dir>0;return`<tr><td>${l}</td><td class="r">${x}${u}</td><td class="r">${y}${u}</td><td class="r"><span class="${good?"up":d?"dn":""}">${d>0?"+":""}${d}${u}${good?" ↗":d?" ↘":""}</span></td></tr>`}).join("")}</tbody>`;
 if(CQ>=same)CQ=0;
 $("qg").innerHTML=pairs.map(([x,y],i)=>{const dv=rank(y.verdict)-rank(x.verdict);return`<button type="button" class="${dv>0?"b":dv<0?"w":""}" data-i="${i}" aria-pressed="${i===CQ}" title="${esc(String(y.id))}">${i+1}</button>`}).join("");
 const [x,y]=pairs[CQ];
 $("qd").innerHTML=`<div><div class="lb"><span>${esc(String(y.id))} · 이전 · ${esc(a.name)}</span>${ctag(x.verdict)}</div><p>${esc(x.question||"")}</p><p>${esc(x.answer||"(답 없음)")}</p><p class="why">${esc(x.reason||"")}</p></div><div><div class="lb"><span>이후 · ${esc(b.name)}</span>${ctag(y.verdict)}</div><p>${esc(y.question||"")}</p><p>${esc(y.answer||"(답 없음)")}</p><p class="why">${esc(y.reason||"")}</p></div>`}
$("cA").addEventListener("change",compareDraw);$("cB").addEventListener("change",compareDraw);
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
    '<span class="mono" style="color:var(--dim);font-size:12px">bot v1-finance · judge m1 · Ctrl+Enter</span><button class="btn" type="submit">봇에게 묻기</button>',
    '<span class="askopt"><select id="askBot" class="mono" aria-label="봇"></select><span class="mono" style="color:var(--dim);font-size:12px">m0 · Ctrl+Enter</span></span><button class="btn" type="submit" id="askGo">봇에게 묻기</button>',
)
rep_re(
    r"/\* ---- ask ---- \*/\n\{const AT=.*?\n(?=/\* ---- question sets)",
    """/* ---- 직접 묻기 (#249): window.pywebview.api.ask_bot → 봇 답 · (시험지에 있으면) m0 판정 ---- */
{let last=null,busy=false;const PGL2=n=>n+"쪽";
 const api=()=>window.pywebview&&window.pywebview.api;
 window.askView=()=>{const S=DATA&&DATA.setup,sel=$("askBot");
  if(S&&!sel.options.length)sel.innerHTML=S.bots.map((b,k)=>`<option value="${k}">${b.example?"예시 · ":""}${esc(b.name)} ${esc(b.version)}</option>`).join("")||'<option value="">봇 설정 없음</option>';
  const qs=(DATA&&DATA.questionSets||[])[0];
  $("sugg").innerHTML=qs?qs.rows.slice(0,3).map(r=>`<button type="button">${esc(r.text||"")}</button>`).join(""):"";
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

out.write_text(t, encoding="utf-8")
print("ok", len(src), "→", len(t))
