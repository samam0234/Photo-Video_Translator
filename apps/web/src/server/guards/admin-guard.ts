import { serverEnv } from "@/server/config/env";
import { ApiError } from "@/server/http/response";

export const ADMIN_HEADER = "x-admin-token";

/**
 * 운영자 전용 기능(웹 언어 학습: 허용 사이트 관리·학습 실행·용어집 수정) 가드.
 * - LEARN_ADMIN_TOKEN 이 있으면 요청 헤더 x-admin-token 이 같아야 한다.
 * - 없으면 개발 서버에서만 허용하고, 프로덕션(배포·데스크톱 앱)에서는 막는다.
 * TODO(Phase 3): 로그인 기능이 생기면 운영자 계정 확인으로 바꾼다.
 */
export function guardAdmin(req: Request): void {
  const token = serverEnv.learnAdminToken;
  if (token) {
    if (req.headers.get(ADMIN_HEADER) !== token) {
      throw new ApiError(401, "UNAUTHORIZED", "운영자 토큰이 맞지 않습니다.");
    }
    return;
  }
  if (serverEnv.isProduction) {
    throw new ApiError(401, "UNAUTHORIZED", "운영자 화면은 LEARN_ADMIN_TOKEN 을 설정해야 사용할 수 있습니다.");
  }
}
