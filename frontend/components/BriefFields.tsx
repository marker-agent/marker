// 봇 설명서 칸. 모두 선택이에요. 봇 등록과 봇 설명서 화면이 같이 써요 (marker ui의 새 검사와 같은 모양).
// name은 봇 설정의 profile 칸 이름과 같아요.
import ui from "./ui.module.css";
import styles from "./BriefFields.module.css";

// 서버가 받는 글자 수 (data-format.md "봇 설명서")
const ITEM_MAX = 1000;
const INSTRUCTIONS_MAX = 4000;

export default function BriefFields() {
  return (
    <>
      <label className={ui.field}>
        <span>
          주제 <small>비워 두면 문서를 보고 채워요 (준비 중)</small>
        </span>
        <input
          className={ui.input}
          name="topic"
          maxLength={ITEM_MAX}
          placeholder="무엇을 알려 주는 봇인지 (예: 도서관 이용 안내)"
        />
      </label>
      <label className={ui.field}>
        <span>
          대상 <small>비워 두면 문서를 보고 채워요 (준비 중)</small>
        </span>
        <input
          className={ui.input}
          name="audience"
          maxLength={ITEM_MAX}
          placeholder="누가 쓰는 봇인지 (예: 도서관을 처음 쓰는 주민)"
        />
      </label>
      <details className={styles.more}>
        <summary>더 보기: 지시문</summary>
        <label className={ui.field}>
          지시문
          <textarea
            className={ui.input}
            name="instructions"
            rows={7}
            maxLength={INSTRUCTIONS_MAX}
            aria-describedby="instructions-hint"
            placeholder="봇에 넣은 프롬프트를 그대로 붙여 넣으세요 (예: 너는 도서관 안내원이야. 해요체로 답하고, 안내문에 없으면 모른다고 해.)"
          />
          <small id="instructions-hint">
            4,000자까지 돼요. 비밀번호나 키는 지우고 넣어 주세요. 지시를 지키는지 보는 기능은 준비
            중이에요.
          </small>
        </label>
      </details>
    </>
  );
}
