---
name: comfyui-lipsync
description: Install and configure audio-driven lipsync in ComfyUI on the user's own computer (SYSTMS-Pose + Sapiens2 + LTX 2.5, MiniMax H3 or Wan 2.2). Use when the user asks to set up, run or fix ComfyUI lipsync, e.g. "립싱크 설정해줘", "ComfyUI 립싱크 설치", "SYSTMS-Pose 세팅", "얼굴 사진이 말하게 해줘", or to make a YouTube Shorts / video where the user's avatar speaks their recorded voice, e.g. "이 녹음으로 쇼츠 만들어줘".
---

# ComfyUI 립싱크 설정

얼굴 사진 1장 + 목소리 파일 → 말하는 영상. 사용자에게는 한국어로 답한다.

`오디오 → Voice Lipsync(입 모양 점) → 영상 모델(LTX 2.5 / MiniMax H3 / Wan 2.2) → 원본 목소리 포함 mp4`

이 스킬은 **ComfyUI가 있는 컴퓨터에서** 실행해야 한다. 클라우드 세션이면 멈추고 데스크탑 로컬 세션에서 열라고 안내한다.

아래에서 `SETUP`은 이 폴더의 `scripts/setup.py`이다. 표준 라이브러리만 쓰므로 아무 Python 3.8+로 실행된다. 모든 단계는 이미 있는 것을 건너뛰므로 다시 실행해도 된다.

## 순서

1. **ComfyUI 찾기.** `custom_nodes/`와 `models/`가 함께 있는 폴더를 찾는다. 흔한 위치: `~/Documents/ComfyUI`(데스크탑 앱), `ComfyUI_windows_portable/ComfyUI`, `~/ComfyUI`. 여러 개면 어느 것을 쓰는지 묻는다. 없으면 공식 ComfyUI Desktop 설치를 안내하고, 한 번 실행한 뒤 계속한다.
2. **점검.** `python SETUP check --comfy DIR`. python을 못 찾으면 ComfyUI를 실행하는 python을 찾아 `--python`으로 넘긴다. 시스템 python으로 대신하지 않는다. 결과를 아래 하드웨어 표와 비교한다.
3. **노드 설치.** `python SETUP nodes --comfy DIR`
4. **1단계 모델.** `python SETUP models --comfy DIR --set pose`
5. **워크플로 복사.** `python SETUP workflow --comfy DIR`
6. **ComfyUI 재시작** 후 `python SETUP verify`. 데스크탑 앱은 포트가 보통 8000이므로 `--url http://127.0.0.1:8000`. 이 시점에 `--only pose_test`가 OK면 된다. 2번 워크플로들은 모델이 없어 FAIL이 정상이다.
7. **1번 워크플로 `lipsync_1_pose_test` 실행.** 사진과 목소리를 넣고 점으로 된 입이 소리와 맞는지 본다. 첫 실행 때 음성 인식 모델(약 318MB)을 자동으로 받는다.
8. **2단계 모델: 셋 다 받는다.** 사용자가 LTX 2.5, MiniMax H3, Wan 2.2를 모두 받아 달라고 요청했다(2026-12-30). 다시 묻지 않는다. `python SETUP models --comfy DIR --set all --dry-run`으로 총 용량과 빈 공간을 확인해 한 줄로 알리고, 공간이 충분하면 `--dry-run` 없이 백그라운드로 실행한다. LTX → H3 → Wan 순서로 받는다. 공간이 모자랄 때만 어느 것을 뺄지 묻는다. 일부가 실패해도 나머지는 계속 받고 끝에 `NOT DONE`으로 알려준다. 같은 명령을 다시 실행하면 빠진 것만 받는다.
9. **ComfyUI 재시작 → `verify`가 네 개 모두 OK → LTX, H3, Wan 순으로 `lipsync_2_*_video`를 하나씩 실행해 본다.** 같은 사진과 목소리로 비교해 가장 나은 것을 추천한다. GPU 메모리가 모자란 모델은 그렇게 알린다. 결과는 `output/SYSTMS_POSE/`.

verify만 통과하고 영상을 실제로 만들어 보지 않았다면 "완료"라고 하지 않는다.

## 주 용도: 내 목소리 + 내 아바타 → 유튜브 쇼츠

사용자의 목적은 본인이 녹음한 말을 본인 아바타가 립싱크하는 쇼츠·영상이다. 설정이 끝나면 여기까지 해준다.

1. ComfyUI에서 `lipsync_2_*` 워크플로를 열어 한 번 성공시킨 뒤 "Export (API)"로 저장하게 한다(예: `ltx_api.json`).
2. `python scripts/shorts.py --voice 녹음.m4a --plan`으로 어떻게 나뉘는지 보여준다. 문장 중간에서 잘리면 `--noise`를 올린다(예: -30).
3. 가장 짧은 문장 하나만 녹음 파일로 잘라 먼저 만들고 입 모양을 확인받는다. 걸린 시간으로 전체 예상 시간을 알려준다.
4. `python scripts/shorts.py --voice 녹음.m4a --avatar 아바타.png --workflow ltx_api.json --out short.mp4`

- ComfyUI 주소가 다르면 `--url`. ffmpeg가 필요하다. 가로 영상은 `--size 896x512 --canvas 1920x1080`(Wan은 832x480, H3는 1024x576).
- 조각은 `short.mp4.parts/`에 남아 중단 후 이어서 되고, 마음에 안 드는 조각 mp4만 지우면 그 조각만 다시 만든다. 같은 시드라 결과도 같으니, 다르게 뽑으려면 API 파일의 시드도 바꾼다(그러면 전체가 다시 만들어진다).
- 모든 조각은 같은 아바타 사진에서 시작하므로 이음매에서 자세가 살짝 튈 수 있다. 쇼츠에서는 그 지점에 확대 컷, 자막 전환, B롤을 넣어 가린다.
- 아바타 이미지: 9:16 세로, 정면, 입이 가려지지 않고 얼굴이 크게. 중앙 기준으로 잘린다. 2D 캐릭터도 노드팩 제작자는 된다고 하지만, 사람 얼굴 비율에서 멀수록 얼굴 인식이 실패할 수 있으니 `lipsync_1_pose_test`로 먼저 확인한다.
- 녹음: 배경음악 없이 목소리만. 음악은 완성 후 편집기에서 넣는다.
- 이음매가 거슬리거나 긴 영상이 주가 되면 **InfiniteTalk**(ComfyUI 공식 문서 `docs.comfy.org/tutorials/video/wan/wan-infinitetalk`)을 제안한다. 앞 장면을 이어받아 길게 늘리는 말하기 전용 모델이다. 표정·카메라를 따로 조종하는 자유도는 SYSTMS-Pose가 높다.

## 영상 모델

| `--set` | 워크플로 | 길이 규칙 (24fps) | GPU 기준 |
|---|---|---|---|
| `ltx` (기본) | `lipsync_2_ltx25_video` | 8n+1, 기본 97 = 약 4초 | 노드팩 제작자는 12~16GB(오프로드). 본체만 약 21GB라 24GB가 편하다 |
| `h3` | `lipsync_2_minimax_h3_video` | 17n+5, 기본 90 = 3.75초 | 본체 약 21GB + 32B 텍스트 인코더. 24GB와 넉넉한 RAM 권장. ComfyUI 0.30 이상 |
| `wan` | `lipsync_2_wan22_video` | 4n+1, 기본 97 = 약 4초 | 제작자 기준 12~16GB |

VRAM 수치는 제작자·커뮤니티 자료이고 직접 재지 않았다. 해상도는 LTX·H3는 32의 배수, Wan은 16의 배수.

- 제작자가 립싱크 데모로 공개한 조합은 **Wan 2.2**다. LTX·H3 워크플로는 표정용 예제 05·06에 립싱크 부분을 연결해 만든 것이라, 입 정확도가 떨어지면 `strength`를 조절하거나 Wan과 비교한다.
- LTX의 포즈 LoRA는 2.3용을 2.5에 쓴다(제작자 예제와 같음). Lightricks 저장소는 약관 동의가 필요할 수 있다.
- 혀 표시(`tongue_hint`)는 Wan에서만 검증돼 LTX·H3에서는 꺼 두었다.
- LTX·H3가 스스로 만드는 소리는 버리고 넣은 목소리를 붙인다.
- 12GB 미만, AMD, Mac은 1단계만 시도하고 최종 영상은 클라우드 GPU를 권한다. 8~12GB NVIDIA는 GGUF를 시도할 수 있다: `city96/ComfyUI-GGUF` 설치, 해당 모델의 GGUF를 찾아(저장소·파일명은 직접 확인) `UNETLoader`를 `UnetLoaderGGUF`로 교체.

## 알아둘 함정

- 원본 예제 04·09·12에 적힌 `Wan2.2-VACE-Fun-A14B-*-fp8_scaled.safetensors`는 검색에서 공개 파일로 확인되지 않았다. Kijai 저장소의 `Wan2_2_Fun_VACE_module_*`는 **모듈**이라 `UNETLoader`에 단독으로 쓸 수 없다. 이 폴더의 워크플로는 Comfy-Org 전체 모델 이름으로 고쳐져 있다.
- 원본 09는 유료 Gemini API 노드가 연결돼 있다. 여기서는 제거해서 로컬로만 돈다. 여러 명이 말하거나 추임새가 섞인 랩이면 원본 08이 나을 수 있다.
- `fps`와 `total_frames`는 Audio Trim, Voice Lipsync, 영상 모델의 길이 노드에서 모두 같아야 한다. 허용되는 프레임 수는 위 표를 따른다. 저장 노드의 fps도 같게 한다.
- 4초보다 긴 음성은 손으로 나누지 말고 `scripts/shorts.py`를 쓴다.
- 반주가 섞이면 입이 어긋난다. 목소리만 분리한 파일을 쓴다.
- 메모리 부족: 해상도를 먼저 줄인다(ImageScale 2개 + 영상 크기 노드. Wan 384x528, LTX·H3 384x512). 그다음 프레임 수를 줄인다.
- 입이 약하거나 과하면 `articulation_style`(`natural`/`animated`/`cartoon`)과 바로 아래 강도 값을 조절한다. 싱크가 늦으면 `lead_frames`를 1.5~2.0으로 올린다.
- 모델 다운로드가 401/403이면 해당 Hugging Face 페이지에서 사용자가 직접 약관에 동의하고 `HF_TOKEN` 환경 변수를 설정해야 한다. 토큰을 채팅에 붙여넣게 하지 않는다.
- 노드가 안 보이면 ComfyUI가 오래된 것이다. 업데이트한 뒤 시작 로그의 `IMPORT FAILED`를 확인한다.

## 사용 조건

Sapiens2 라이선스는 딥페이크, 실존 인물 사칭, 기만적 콘텐츠를 금지한다. AI로 만든 얼굴이나 동의받은 본인·타인의 얼굴만 쓴다. LTX와 MiniMax H3는 각각 자체 커뮤니티 라이선스가 있으니 상업적으로 쓰기 전에 모델 페이지에서 확인한다.

## 검증 상태

클라우드에서 확인한 것: setup.py의 점검·다운로드(이어받기, 체크섬)·복사·verify를 모의 서버로 테스트, 네 워크플로의 연결 무결성, shorts.py의 분할·대기열·이어 붙이기(모의 ComfyUI 서버와 실제 ffmpeg).
확인하지 못한 것: 실제 ComfyUI 구동, `nodes` 설치 명령, 실제 Hugging Face 다운로드, GPU 영상 생성. 문제가 생기면 이쪽부터 의심한다.
