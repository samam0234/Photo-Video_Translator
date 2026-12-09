; electron-builder NSIS 사용자 스크립트 (UTF-8 BOM 으로 저장 — 한국어 메시지 때문)
;
; 설치: 설치 프로그램이 실행된 폴더($EXEDIR)를 기록한다 → 앱 첫 실행 때 그 폴더에서 런타임 팩·모델 팩을 찾는다.
;       (배포 방식 A: 설치 파일과 팩 파일을 같은 폴더에 받아 두고 설치)
;
; 제거: AI 모델·내장 Ollama·작업 결과(%LOCALAPPDATA%\PhotoVideoTranslator, 약 12GB)를 지울지 묻는다.
;   - 업데이트 설치(--updated)일 때는 묻지 않고 항상 남긴다 (모델을 다시 설치하지 않게)
;   - 조용한 제거(/S)는 남긴다. 함께 지우려면 /S --delete-app-data
;   - 남겨 두면 다시 설치했을 때 팩 설치 없이 바로 실행된다

!macro customInstall
  FileOpen $0 "$INSTDIR\pack-source.txt" w
  FileWrite $0 "$EXEDIR"
  FileClose $0
!macroend

!macro customUnInstall
  Delete "$INSTDIR\pack-source.txt"

  ${ifNot} ${isUpdated}
    ReadEnvStr $R6 LOCALAPPDATA
    StrCpy $R8 "0"

    ClearErrors
    ${GetParameters} $R9
    ${GetOptions} $R9 "--delete-app-data" $R7
    ${ifNot} ${Errors}
      StrCpy $R8 "1"
    ${elseIf} ${FileExists} "$R6\PhotoVideoTranslator\*.*"
      ${if} ${Cmd} `MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "AI 모델과 번역 기록(약 12GB)도 함께 삭제할까요?$\r$\n$\r$\n위치: $R6\PhotoVideoTranslator$\r$\n$\r$\n[예] 모두 삭제해 디스크 공간을 확보합니다.$\r$\n[아니요] 남겨 둡니다. 다시 설치하면 모델 설치 없이 바로 사용할 수 있습니다." /SD IDNO IDYES`
        StrCpy $R8 "1"
      ${endIf}
    ${endIf}

    ${if} $R8 == "1"
      ; 앱이 강제 종료돼 내장 Ollama 가 남아 있으면 파일이 잠겨 지워지지 않으므로 먼저 종료 (이 폴더에서 실행된 것만)
      nsExec::Exec `powershell.exe -NoProfile -NonInteractive -Command "Get-Process ollama,llama-server -ErrorAction SilentlyContinue | Where-Object { $$_.Path -like '$R6\PhotoVideoTranslator\*' } | Stop-Process -Force"`
      Pop $R7
      DetailPrint "AI 모델·데이터 삭제: $R6\PhotoVideoTranslator"
      RMDir /r "$R6\PhotoVideoTranslator"
      ReadEnvStr $R6 APPDATA
      RMDir /r "$R6\Photo Video Translator"
    ${endIf}
  ${endIf}
!macroend
