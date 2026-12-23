// 봇 설명서 칸 다섯 개 (모두 선택). 봇 등록과 봇 설명서 화면이 같이 써요.
// name은 봇 설정의 profile 칸 이름과 같아요.
import ui from "./ui.module.css";

// 서버가 받는 글자 수 (data-format.md "봇 설명서")
const ITEM_MAX = 1000;
const INSTRUCTIONS_MAX = 4000;

export default function BriefFields() {
  return (
    <>
      <label className={ui.field}>
        <span>
          주제 <small>선택 · 봇이 무엇에 대해 답하나요?</small>
        </span>
        <input
          className={ui.input}
          name="topic"
          maxLength={ITEM_MAX}
          placeholder="예: 도서관 이용 안내"
        />
      </label>
      <label className={ui.field}>
        <span>
          대상 <small>선택 · 누가 이 봇과 얘기하나요?</small>
        </span>
        <input
          className={ui.input}
          name="audience"
          maxLength={ITEM_MAX}
          placeholder="예: 도서관을 처음 쓰는 주민"
        />
      </label>
      <label className={ui.field}>
        <span>
          해야 할 것 <small>선택</small>
        </span>
        <textarea
          className={ui.input}
          name="must"
          maxLength={ITEM_MAX}
          rows={2}
          placeholder="예: 답할 때 안내문 몇 쪽인지 같이 알려 주기"
        />
      </label>
      <label className={ui.field}>
        <span>
          하면 안 되는 것 <small>선택</small>
        </span>
        <textarea
          className={ui.input}
          name="must_not"
          maxLength={ITEM_MAX}
          rows={2}
          placeholder="예: 안내문에 없는 서비스를 된다고 말하지 않기"
        />
      </label>
      <label className={ui.field}>
        <span>
          지시문 <small>선택</small>
        </span>
        <textarea
          className={ui.input}
          name="instructions"
          rows={4}
          maxLength={INSTRUCTIONS_MAX}
          aria-describedby="instructions-hint"
        />
        <small id="instructions-hint">
          봇에 넣은 명령문을 붙여 넣어 두세요. 비워도 돼요. (지시를 지키는지 보는 기능은 준비
          중이에요)
        </small>
      </label>
    </>
  );
}
