// 페이지는 이 파일만 불러요: import { getReport } from "@/lib/api";
// .env의 NEXT_PUBLIC_USE_FAKE=true면 가짜, 아니면 진짜 서버를 불러요.
import * as fake from "./fake";
import * as client from "./client";

const api = process.env.NEXT_PUBLIC_USE_FAKE === "true" ? fake : client;

export const {
  getReport,
  getTurn,
  getJudgeRuns,
  getRun,
  getRunTurns,
  getCompare,
  getDocuments,
  getDocumentPages,
  getQuestions,
  uploadDocument,
  askBot,
  getBots,
  createBot,
  uploadQuestionSet,
  startRun,
  stopRun,
  exampleRun,
  canMakeQuestions,
  makeQuestions,
  getQuestionDraft,
  recheckQuestion,
  saveQuestionReview,
  canReport,
  reportTurn,
  getAdmin,
} = api;
export type * from "./types";
