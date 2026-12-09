; electron-builder NSIS 사용자 스크립트 (UTF-8 BOM 으로 저장 — 한국어 메시지 때문)
;
; 제거: 번역 기록·작업 결과(%LOCALAPPDATA%\PhotoVideoTranslator)를 지울지 묻는다.
;   - 업데이트 설치(--updated)일 때는 묻지 않고 항상 남긴다
;   - 조용한 제거(/S)는 남긴다. 함께 지우려면 /S --delete-app-data

!macro customUnInstall
  ${ifNot} ${isUpdated}
    ReadEnvStr $R6 LOCALAPPDATA
    StrCpy $R8 "0"

    ClearErrors
    ${GetParameters} $R9
    ${GetOptions} $R9 "--delete-app-data" $R7
    ${ifNot} ${Errors}
      StrCpy $R8 "1"
    ${elseIf} ${FileExists} "$R6\PhotoVideoTranslator\*.*"
      ${if} ${Cmd} `MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "번역 기록과 작업 결과도 함께 삭제할까요?$\r$\n$\r$\n위치: $R6\PhotoVideoTranslator$\r$\n$\r$\n[예] 모두 삭제합니다.$\r$\n[아니요] 남겨 둡니다. 다시 설치하면 기록을 이어서 볼 수 있습니다." /SD IDNO IDYES`
        StrCpy $R8 "1"
      ${endIf}
    ${endIf}

    ${if} $R8 == "1"
      DetailPrint "데이터 삭제: $R6\PhotoVideoTranslator"
      RMDir /r "$R6\PhotoVideoTranslator"
      ReadEnvStr $R6 APPDATA
      RMDir /r "$R6\Photo Video Translator"
    ${endIf}
  ${endIf}
!macroend
