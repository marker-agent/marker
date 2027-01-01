// 테스트 케이스 파일(엑셀 · CSV)을 서버가 받는 JSONL로 바꿔요. 라이브러리 없이 브라우저 기능만 써요.
// 첫 줄은 칸 이름이에요: 질문(꼭 필요) · 정답 · 문서 · 쪽 · 번호
import type { ApiError } from "@/lib/api";

const COLUMNS: Record<string, string[]> = {
  text: ["질문", "테스트 케이스", "question", "text"],
  gold_answer: ["정답", "기대 답변", "답", "answer", "gold_answer", "expected"],
  gold_source: ["문서", "파일", "근거 문서", "source", "gold_source"],
  gold_pages: ["쪽", "페이지", "근거 쪽", "page", "pages", "gold_pages"],
  id: ["번호", "id", "no"],
};

function fail(message: string): never {
  const error: ApiError = { code: "bad_sheet", message };
  throw error;
}

/** 엑셀에서 저장한 CSV는 한글이 EUC-KR일 때가 많아요 */
function decode(bytes: ArrayBuffer): string {
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder("euc-kr").decode(bytes);
  }
}

/** 따옴표 안의 쉼표와 줄바꿈은 글자로 읽어요 */
export function readCsv(text: string): string[][] {
  const rows: string[][] = [[""]];
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const row = rows[rows.length - 1];
    const ch = text[i];
    if (quoted) {
      if (ch !== '"') row[row.length - 1] += ch;
      else if (text[i + 1] === '"') row[row.length - 1] += text[i++];
      else quoted = false;
    } else if (ch === '"' && !row[row.length - 1].trim()) {
      // 칸의 맨 앞에 있을 때만 여는 따옴표예요. 15" 같은 글자가 뒤를 다 삼키지 않게
      row[row.length - 1] = "";
      quoted = true;
    } else if (ch === ",") row.push("");
    else if (ch === "\n") rows.push([""]);
    else if (ch !== "\r") row[row.length - 1] += ch;
  }
  return rows;
}

/** xlsx는 zip이에요. 맨 끝의 목록에서 파일 자리를 찾아 그 파일만 풀어요 */
async function unzip(buffer: ArrayBuffer): Promise<(name: string) => Promise<Document | null>> {
  const view = new DataView(buffer);
  let end = buffer.byteLength - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) fail("엑셀 파일을 읽지 못했어요. .xlsx로 저장한 파일인지 확인해 주세요");
  const files = new Map<string, { method: number; size: number; at: number }>();
  let at = view.getUint32(end + 16, true);
  for (let i = view.getUint16(end + 10, true); i > 0; i--) {
    const length = view.getUint16(at + 28, true);
    files.set(new TextDecoder().decode(new Uint8Array(buffer, at + 46, length)), {
      method: view.getUint16(at + 10, true),
      size: view.getUint32(at + 20, true),
      at: view.getUint32(at + 42, true),
    });
    at += 46 + length + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
  }
  return async (name) => {
    const file = files.get(name);
    if (!file) return null;
    const from =
      file.at + 30 + view.getUint16(file.at + 26, true) + view.getUint16(file.at + 28, true);
    const packed = new Blob([new Uint8Array(buffer, from, file.size)]);
    const plain = file.method
      ? packed.stream().pipeThrough(new DecompressionStream("deflate-raw"))
      : packed.stream();
    const xml = await new Response(plain).text();
    return new DOMParser().parseFromString(xml, "application/xml");
  };
}

const textOf = (node: Element) =>
  [...node.getElementsByTagName("t")]
    .filter((t) => t.parentElement.tagName !== "rPh") // 일본어 읽는 법은 빼요
    .map((t) => t.textContent)
    .join("");

/** 엑셀이 번호로만 적는 기본 서식 중 값이 달라 보이는 것 (퍼센트 · 날짜 · 시각) */
function builtIn(id: number): string {
  if (id === 9 || id === 10) return "%";
  if (id === 22) return "y h:m";
  if (id === 18 || id === 20) return "h:m";
  if (id === 19 || id === 21) return "h:m:s";
  if (id === 46) return "[h]:m:s";
  if (id === 45 || id === 47) return "m:s";
  if ((id >= 14 && id <= 17) || (id >= 27 && id <= 36) || (id >= 50 && id <= 58)) return "y";
  return "";
}

/** 칸의 서식들. 따옴표와 대괄호 안의 글자는 서식 기호가 아니라서 빼요 */
function looksOf(styles: Document | null): string[] {
  const own = new Map(
    [...(styles?.getElementsByTagName("numFmt") ?? [])].map((format) => [
      Number(format.getAttribute("numFmtId")),
      (format.getAttribute("formatCode") ?? "")
        .replace(/"[^"]*"|\[(?![hms]+\])[^\]]*\]|\\./gi, "")
        .toLowerCase(),
    ]),
  );
  const used = styles?.getElementsByTagName("cellXfs")[0]?.getElementsByTagName("xf") ?? [];
  return [...used].map((xf) => {
    const id = Number(xf.getAttribute("numFmtId"));
    return own.get(id) ?? builtIn(id);
  });
}

/** 숫자 칸을 엑셀에 보이는 뜻대로: 0.75는 75%, 46023은 2026-01-01, 0.30000000000000004는 0.3 */
export function asShown(value: string, look: string, from1904 = false): string {
  const n = Number(value);
  if (!value.trim() || Number.isNaN(n)) return value;
  if (look.includes("%")) return `${Number((n * 100).toPrecision(10))}%`;
  const day = /[yd]/.test(look);
  const clock = /[hs]/.test(look);
  if ((day || clock) && n >= 0 && n < 2958466) {
    const seconds = Math.round(n * 86400);
    const rest = seconds % 86400;
    const first = from1904 ? Date.UTC(1904, 0, 1) : Date.UTC(1899, 11, 30);
    const date = new Date(first + (seconds - rest) * 1000).toISOString().slice(0, 10);
    if (day && !clock && !rest) return date;
    const two = (part: number) => String(part).padStart(2, "0");
    const long = look.includes("["); // [h]: 24시간이 넘어도 이어서 센 시간
    if (clock && !look.includes("h"))
      return `${Math.floor((long ? seconds : rest % 3600) / 60)}:${two(rest % 60)}`;
    const hour = Math.floor((long && !day ? seconds : rest) / 3600);
    const tail = look.includes("s") && rest % 60 ? `:${two(rest % 60)}` : "";
    const time = `${hour}:${two(Math.floor(rest / 60) % 60)}${tail}`;
    return day && n >= 1 ? `${date} ${time}` : time;
  }
  return /^-?\d+$/.test(value) ? value : String(Number(n.toPrecision(15)));
}

/** 첫 번째 시트만 읽어요 */
async function readXlsx(buffer: ArrayBuffer): Promise<string[][]> {
  const open = await unzip(buffer);
  const [book, links, strings, styles] = await Promise.all([
    open("xl/workbook.xml"),
    open("xl/_rels/workbook.xml.rels"),
    open("xl/sharedStrings.xml"),
    open("xl/styles.xml"),
  ]);
  const id = book?.getElementsByTagName("sheet")[0]?.getAttribute("r:id");
  const target = [...(links?.getElementsByTagName("Relationship") ?? [])]
    .find((link) => link.getAttribute("Id") === id)
    ?.getAttribute("Target");
  const sheet = target && (await open(target.startsWith("/") ? target.slice(1) : `xl/${target}`));
  if (!sheet) fail("엑셀 파일에서 시트를 찾지 못했어요");
  const shared = [...(strings?.getElementsByTagName("si") ?? [])].map(textOf);
  const looks = looksOf(styles);
  const since = book.getElementsByTagName("workbookPr")[0]?.getAttribute("date1904");
  const from1904 = since === "1" || since === "true";
  return [...sheet.getElementsByTagName("row")].map((row) => {
    const cells: string[] = [];
    for (const cell of row.getElementsByTagName("c")) {
      const letters = cell.getAttribute("r")?.match(/^[A-Z]+/)?.[0];
      const column = letters
        ? [...letters].reduce((n, ch) => n * 26 + ch.charCodeAt(0) - 64, 0) - 1
        : cells.length;
      const value = cell.getElementsByTagName("v")[0]?.textContent ?? "";
      const type = cell.getAttribute("t");
      if (type === "s") cells[column] = shared[Number(value)];
      else if (type === "inlineStr") cells[column] = textOf(cell);
      else if (!type || type === "n")
        cells[column] = asShown(value, looks[Number(cell.getAttribute("s"))] ?? "", from1904);
      else cells[column] = value;
    }
    return Array.from(cells, (cell) => cell ?? "");
  });
}

/** "12, 15~17"을 [12, 15, 16, 17]로. 엑셀이 12를 12.0으로 적기도 해요 */
function readPages(text: string): number[] {
  const pages = [
    ...text.replace(/(\d)\.0+(?!\d)/g, "$1").matchAll(/(\d+)(?:\s*[~\-–—]\s*(\d+))?/g),
  ];
  return [
    ...new Set(
      pages.flatMap(([, from, to]) => {
        const many = to ? Number(to) - Number(from) : 0;
        // 거꾸로 적었거나 너무 넓으면 적힌 두 쪽만 읽어요
        if (many < 0 || many > 50) return [Number(from), Number(to)];
        return Array.from({ length: many + 1 }, (_, i) => Number(from) + i);
      }),
    ),
  ];
}

export const isSheet = (file: File) => /\.(xlsx|csv|jsonl)$/i.test(file.name);

/** 서버에 올릴 JSONL 파일. 모양이 안 맞으면 무엇이 틀렸는지 알려 줘요 */
export async function toQuestionFile(file: File): Promise<File> {
  if (/\.jsonl$/i.test(file.name)) return file;
  const bytes = await file.arrayBuffer();
  const sheet = /\.xlsx$/i.test(file.name) ? await readXlsx(bytes) : readCsv(decode(bytes));
  // 빈 줄은 건너뛰고, 파일에서 몇 번째 줄인지는 기억해요
  const rows = sheet
    .map((cells, i) => ({ cells, line: i + 1 }))
    .filter(({ cells }) => cells.some((cell) => cell.trim()));
  const names = (rows[0]?.cells ?? []).map((cell) =>
    cell
      .replace(/^\uFEFF/, "")
      .trim()
      .toLowerCase(),
  );
  const columns = Object.entries(COLUMNS).map(([key, known]) => ({
    key,
    at: names.findIndex((name) => known.includes(name)),
  }));
  if (columns[0].at < 0)
    fail("첫 줄에 '질문' 칸이 있어야 해요. 정답 · 문서 · 쪽 칸은 있으면 읽어요");
  if (rows.length < 2) fail("파일에 질문이 없어요");
  const idAt = columns.find(({ key }) => key === "id").at;
  const given = rows.slice(1).map(({ cells }) => (cells[idAt] ?? "").trim());
  // 번호가 하나라도 비었거나 겹치면 순서대로 새로 매겨요
  const keepIds = given.every(Boolean) && new Set(given).size === given.length;
  const lines = rows.slice(1).map(({ cells: row, line: where }, i) => {
    const line: Record<string, unknown> = { id: keepIds ? given[i] : String(i + 1) };
    for (const { key, at } of columns) {
      const value = (row[at] ?? "").trim();
      if (!value || key === "id") continue;
      if (key === "gold_pages" && /^\d{4}-\d{2}-\d{2}/.test(value))
        fail(
          `${where}번째 줄의 쪽이 날짜로 바뀌어 있어요. 엑셀에서 쪽 칸을 '텍스트'로 바꾸고 다시 적어 주세요`,
        );
      line[key] = key === "gold_pages" ? readPages(value) : value;
    }
    if (!line.text) fail(`${where}번째 줄에 질문이 없어요`);
    return JSON.stringify(line);
  });
  return new File([lines.join("\n")], file.name.replace(/\.\w+$/, ".jsonl"));
}
