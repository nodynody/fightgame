---
name: comfyui-lipsync
description: Install and configure audio-driven lipsync in ComfyUI on the user's own computer (SYSTMS-Pose + Sapiens2 + Wan 2.2 Fun VACE). Use when the user asks to set up, run or fix ComfyUI lipsync, e.g. "립싱크 설정해줘", "ComfyUI 립싱크 설치", "SYSTMS-Pose 세팅", "얼굴 사진이 말하게 해줘".
---

# ComfyUI 립싱크 설정

얼굴 사진 1장 + 목소리 파일 → 말하는 영상. 사용자에게는 한국어로 답한다.

`오디오 → Voice Lipsync(입 모양 점) → Wan 2.2 Fun VACE(영상) → 소리 포함 mp4`

이 스킬은 **ComfyUI가 있는 컴퓨터에서** 실행해야 한다. 클라우드 세션이면 멈추고 데스크탑 로컬 세션에서 열라고 안내한다.

아래에서 `SETUP`은 이 폴더의 `scripts/setup.py`이다. 표준 라이브러리만 쓰므로 아무 Python 3.8+로 실행된다. 모든 단계는 이미 있는 것을 건너뛰므로 다시 실행해도 된다.

## 순서

1. **ComfyUI 찾기.** `custom_nodes/`와 `models/`가 함께 있는 폴더를 찾는다. 흔한 위치: `~/Documents/ComfyUI`(데스크탑 앱), `ComfyUI_windows_portable/ComfyUI`, `~/ComfyUI`. 여러 개면 어느 것을 쓰는지 묻는다. 없으면 공식 ComfyUI Desktop 설치를 안내하고, 한 번 실행한 뒤 계속한다.
2. **점검.** `python SETUP check --comfy DIR`. python을 못 찾으면 ComfyUI를 실행하는 python을 찾아 `--python`으로 넘긴다. 시스템 python으로 대신하지 않는다. 결과를 아래 하드웨어 표와 비교한다.
3. **노드 설치.** `python SETUP nodes --comfy DIR`
4. **1단계 모델.** `python SETUP models --comfy DIR --set pose`
5. **워크플로 복사.** `python SETUP workflow --comfy DIR`
6. **ComfyUI 재시작** 후 `python SETUP verify`. 데스크탑 앱은 포트가 보통 8000이므로 `--url http://127.0.0.1:8000`. 이 시점에 1번 워크플로는 OK, 2번은 모델이 없어 FAIL이 정상이다.
7. **1번 워크플로 `lipsync_1_pose_test` 실행.** 사진과 목소리를 넣고 점으로 된 입이 소리와 맞는지 본다. 첫 실행 때 음성 인식 모델(약 318MB)을 자동으로 받는다.
8. **2단계 모델.** 먼저 `python SETUP models --comfy DIR --set wan --dry-run`으로 실제 총 용량을 사용자에게 알리고 동의를 받는다. 수십 GB다. 그다음 `--dry-run` 없이 실행한다. 오래 걸리므로 백그라운드로 돌린다. 끊기면 같은 명령으로 이어받는다.
9. **ComfyUI 재시작 → `verify`가 둘 다 OK → `lipsync_2_wan22_video` 실행.** 결과는 `output/SYSTMS_POSE/`.

verify만 통과하고 영상을 실제로 만들어 보지 않았다면 "완료"라고 하지 않는다.

## 하드웨어

| GPU | 방법 |
|---|---|
| NVIDIA 12GB 이상 | 그대로 진행 (노드팩 제작자 기준 12~16GB) |
| NVIDIA 8~12GB | 1단계까지 진행. 2단계는 아래 "GGUF" |
| 8GB 미만, AMD, Mac | 1단계만 시도. 최종 영상은 클라우드 GPU를 권한다 |

모델을 번갈아 메모리로 옮기므로 시스템 RAM도 넉넉해야 한다. 부족하면 매우 느려진다.

**GGUF:** `city96/ComfyUI-GGUF` 노드를 설치하고 Hugging Face에서 `Wan2.2-VACE-Fun-A14B` GGUF(High/Low 한 쌍, Q4)를 찾는다. 저장소와 파일명은 받기 전에 직접 확인한다. 2번 워크플로의 `UNETLoader` 2개를 `UnetLoaderGGUF`로 바꾼다. 나머지는 그대로다.

## 알아둘 함정

- 원본 예제 04·09·12에 적힌 `Wan2.2-VACE-Fun-A14B-*-fp8_scaled.safetensors`는 검색에서 공개 파일로 확인되지 않았다. Kijai 저장소의 `Wan2_2_Fun_VACE_module_*`는 **모듈**이라 `UNETLoader`에 단독으로 쓸 수 없다. 이 폴더의 워크플로는 Comfy-Org 전체 모델 이름으로 고쳐져 있다.
- 원본 09는 유료 Gemini API 노드가 연결돼 있다. 여기서는 제거해서 로컬로만 돈다. 여러 명이 말하거나 추임새가 섞인 랩이면 원본 08이 나을 수 있다.
- `fps`와 `total_frames`는 Audio Trim, Voice Lipsync, WanVaceToVideo에서 같아야 한다. `total_frames`는 4의 배수+1 (24fps: 49=2초, 97=4초). 저장 노드의 fps도 같게 한다.
- 긴 음성은 Audio Trim의 `audio_offset_sec`를 옮기며 약 4초씩 나눠 만든다.
- 반주가 섞이면 입이 어긋난다. 목소리만 분리한 파일을 쓴다.
- 메모리 부족: 512x704를 384x528로(ImageScale 2개 + WanVaceToVideo), 그다음 프레임 수를 줄인다.
- 입이 약하거나 과하면 `articulation_style`(`natural`/`animated`/`cartoon`)과 바로 아래 강도 값을 조절한다. 싱크가 늦으면 `lead_frames`를 1.5~2.0으로 올린다.
- 모델 다운로드가 401/403이면 해당 Hugging Face 페이지에서 사용자가 직접 약관에 동의하고 `HF_TOKEN` 환경 변수를 설정해야 한다. 토큰을 채팅에 붙여넣게 하지 않는다.
- 노드가 안 보이면 ComfyUI가 오래된 것이다. 업데이트한 뒤 시작 로그의 `IMPORT FAILED`를 확인한다.

## 사용 조건

Sapiens2 라이선스는 딥페이크, 실존 인물 사칭, 기만적 콘텐츠를 금지한다. AI로 만든 얼굴이나 동의받은 본인·타인의 얼굴만 쓴다.

## 검증 상태

클라우드에서 확인한 것: setup.py의 점검·다운로드(이어받기, 체크섬)·복사·verify를 모의 서버로 테스트, 두 워크플로의 연결 무결성.
확인하지 못한 것: 실제 ComfyUI 구동, `nodes` 설치 명령, 실제 Hugging Face 다운로드, GPU 영상 생성. 문제가 생기면 이쪽부터 의심한다.
