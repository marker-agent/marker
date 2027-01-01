// 사용법 창의 그림 3장. 글은 모두 지어낸 예시예요. 움직임을 줄이는 설정이면 다 그려진 그림만 보여 줘요.
import { Fragment } from "react";
import s from "./GuideFilm.module.css";

export const FILMS = [
  <Fragment key="0">
    <span
      className={s.ist}
      role="img"
      aria-label="챗봇은 30일 안에 돌려준다고 답했지만 약관 12쪽에는 15일 이내라고 쓰여 있어서 오답이 돼요"
    >
      <span className={`${s.ipd} ${s.i1p}`} style={{ "--d": "0.9s" } as React.CSSProperties}>
        <span className={s.iph}>
          <span>건강보험 약관.pdf</span>
          <span>12 / 48</span>
        </span>
        <span className={s.ipt}>
          제10조 (보험금을 받는 방법) 보험금을 받으려면 청구서와 진단서를 회사에 냅니다. 서류는
          우편이나 앱으로 낼 수 있습니다.
        </span>
        <b>제12조 (해지환급금을 주는 때)</b>
        <span className={s.ipk}>
          계약이 해지되면 해지된 날부터{" "}
          <mark className={s.hg} style={{ "--d": "1.7s" } as React.CSSProperties}>
            15일 이내에
          </mark>{" "}
          해지환급금을 지급합니다.
        </span>
        <span className={s.ipt}>
          제13조 (계약을 다시 살리기) 해지된 뒤 3년 안에 다시 신청할 수 있습니다. 이때 밀린 보험료와
          이자를 함께 냅니다.
        </span>
      </span>
      <span className={s.ich}>
        <span className={s.ichh}>
          <i></i>보험 약관 안내봇
        </span>
        <span className={`${s.iu} ${s.up}`} style={{ "--d": "0.15s" } as React.CSSProperties}>
          해지하면 환급금은 언제 들어와요?
        </span>
        <span className={`${s.ib} ${s.up}`} style={{ "--d": "0.5s" } as React.CSSProperties}>
          해지하신 날부터{" "}
          <mark className={s.hr2} style={{ "--d": "1.3s" } as React.CSSProperties}>
            30일 안에
          </mark>{" "}
          돌려드려요.
        </span>
        <span className={`${s.iv} ${s.pop}`} style={{ "--d": "2.2s" } as React.CSSProperties}>
          <b>오답</b>약관 12쪽에는 15일
        </span>
      </span>
    </span>
  </Fragment>,
  <Fragment key="1">
    <span
      className={s.ist}
      role="img"
      aria-label="문서에서 만든 질문 목록에서 질문과 정답을 고친 뒤 평가를 시작해요"
    >
      <span className={`${s.ipd} ${s.i2p}`} style={{ "--d": "0.5s" } as React.CSSProperties}>
        <span className={s.iph}>
          <span>건강보험 약관.pdf</span>
          <span>12 / 48</span>
        </span>
        <span className={s.ipt}>
          제10조 (보험금을 받는 방법) 보험금을 받으려면 청구서와 진단서를 회사에 냅니다. 서류는
          우편이나 앱으로 낼 수 있습니다.
        </span>
        <b>제12조 (해지환급금을 주는 때)</b>
        <span className={s.ipk}>
          계약이 해지되면 해지된 날부터{" "}
          <mark className={s.hg} style={{ "--d": "1.1s" } as React.CSSProperties}>
            15일 이내에
          </mark>{" "}
          해지환급금을 지급합니다.
        </span>
        <span className={s.ipt}>
          제13조 (계약을 다시 살리기) 해지된 뒤 3년 안에 다시 신청할 수 있습니다. 이때 밀린 보험료와
          이자를 함께 냅니다.
        </span>
      </span>
      <span className={s.iql}>
        <span className={s.iqh}>
          <b>테스트 케이스 검토 10</b>
          <span className={s.iqb}>평가 실행</span>
        </span>
        <span className={`${s.iq} ${s.up}`} style={{ "--d": "0.1s" } as React.CSSProperties}>
          <span className={s.iqr}>
            <small>#01</small>
            <b>보험료를 못 내면 바로 해지돼요?</b>
            <em>10쪽</em>
          </span>
        </span>
        <span
          className={`${s.iq} ${s.up} ${s.on}`}
          style={{ "--d": "0.24s" } as React.CSSProperties}
        >
          <span className={s.iqr}>
            <small>#02</small>
            <b>해지하면 환급금은 언제 들어와요?</b>
            <em>12쪽</em>
          </span>
          <span className={s.iqe}>
            <small>정답</small>
            <span className={s.iqf}>
              해지된 날부터 15일 이내<i className={s.crt}></i>
            </span>
          </span>
        </span>
        <span className={`${s.iq} ${s.up}`} style={{ "--d": "0.38s" } as React.CSSProperties}>
          <span className={s.iqr}>
            <small>#03</small>
            <b>서류를 늦게 내면 언제부터 계산해요?</b>
            <em>12쪽, 40쪽</em>
          </span>
        </span>
        <span className={`${s.iq} ${s.up}`} style={{ "--d": "0.52s" } as React.CSSProperties}>
          <span className={s.iqr}>
            <small>#04</small>
            <b>치과 치료도 보장돼요?</b>
            <em>30쪽</em>
          </span>
        </span>
      </span>
    </span>
  </Fragment>,
  <Fragment key="2">
    <div
      className={`${s.film} ${s.ist}`}
      role="img"
      aria-label="문서와 봇을 넣으면 질문이 생기고, 답이 채점되고, 틀린 답을 누르면 원문의 그 쪽에 형광펜이 그어져요"
    >
      <div className={s.fsc}>
        <div className={s.fm}>
          <span className={s.fa}>
            <span className={`${s.fc} ${s.c1}`}>
              <i className={s.pg}>
                <b>건강보험 약관</b>
                <span>제1조 (목적) 이 약관은</span>
                <span>계약의 내용을 정합니다</span>
              </i>
              건강보험 약관.pdf
            </span>
            <span className={`${s.fc} ${s.c2}`}>
              <i className={s.bb}>
                <span>무엇이든 물어보세요</span>
              </i>
              보험 약관 안내봇
            </span>
          </span>
          <span className={s.fb}>
            <span className={`${s.fr} ${s.r0}`}>
              <b className={`${s.v0} ${s.ok}`}>정답</b>보험료를 못 내면 해지돼요?
            </span>
            <span className={`${s.fr} ${s.r1}`}>
              <b className={`${s.v1} ${s.no}`}>오답</b>해지하면 언제 돌려줘요?
            </span>
            <span className={`${s.fr} ${s.r2}`}>
              <b className={`${s.v2} ${s.ok}`}>정답</b>진단서는 꼭 내야 해요?
            </span>
            <span className={`${s.fr} ${s.r3}`}>
              <b className={`${s.v3} ${s.no}`}>오답</b>치과 치료도 보장돼요?
            </span>
            <span className={s.fd}>
              <small>응답</small>
              <mark>30일 안에</mark> 돌려드려요
            </span>
          </span>
        </div>
        <div className={s.fp}>
          <span className={`${s.pp} ${s.p1}`}>
            <b>건강보험 약관</b>
            <span>
              제1조 (목적) 이 약관은 계약자와 회사가 맺은 건강보험 계약의 내용을 정합니다.
            </span>
            <span>제2조 (용어) 보험금은 아프거나 다쳤을 때 회사가 주는 돈입니다.</span>
            <small>1쪽</small>
          </span>
          <span className={`${s.pp} ${s.p2}`}>
            <b>제12조 (해지환급금)</b>
            <em>
              해지된 날부터 <mark>15일 이내에</mark> 지급합니다
            </em>
            <span>제13조 (계약을 다시 살리기) 해지된 뒤 3년 안에 다시 신청할 수 있습니다.</span>
            <small>12쪽</small>
          </span>
        </div>
        <svg
          className={s.cur}
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="#141414"
          stroke="#fff"
          strokeWidth="1.6"
        >
          <path d="M5 3v16l4.500-4 2.800 6.200 2.700-1.200-2.800-6H18z" />
        </svg>
      </div>
      <div className={s.fs}>
        <span className={s.s0}>봇과 문서 넣기</span>
        <span className={s.s1}>테스트 케이스 생성</span>
        <span className={s.s2}>채점</span>
        <span className={s.s3}>원문에서 확인</span>
      </div>
    </div>
  </Fragment>,
];
