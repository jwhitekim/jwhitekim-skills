---
name: kakao-map
description: "Use when finding Korean places, addresses or coordinates with the Kakao Local API — searching places by keyword near an area, converting an address to latitude/longitude, or a coordinate to an address — \"강남역 근처 카페 찾아줘\", \"이 주소 좌표 알려줘\", \"이 좌표 무슨 주소야\"."
---

# kakao-map

카카오 로컬 API로 국내 장소를 찾고 주소와 좌표를 서로 바꾼다.

## 실행

Python 3 표준 라이브러리만 쓴다.

```bash
python3 ${CLAUDE_SKILL_DIR}/scripts/kakao.py place "카페" --near "강남역" --radius 500 --text
python3 ${CLAUDE_SKILL_DIR}/scripts/kakao.py place "국립중앙박물관"
python3 ${CLAUDE_SKILL_DIR}/scripts/kakao.py geocode "서울 중구 세종대로 110"
python3 ${CLAUDE_SKILL_DIR}/scripts/kakao.py reverse 126.9780 37.5665
```

| 명령 | 동작 |
|---|---|
| `place <키워드>` | 키워드로 장소 검색. 중심이 없으면 전국에서 정확도순 |
| `geocode <주소>` | 주소 → 좌표. 지번·도로명 모두 받는다 |
| `reverse <경도> <위도>` | 좌표 → 도로명·지번 주소 |

`place` 옵션:

| 옵션 | 동작 |
|---|---|
| `--near <지역>` | 그 주소나 지명의 좌표를 먼저 찾아 거리순으로 검색 |
| `--x`, `--y` | 중심 좌표(경도, 위도)를 직접 준다. `--near`와 함께 주면 `--near`가 우선한다 |
| `--radius M` | 반경(m). 기본 2000, 최대 20000. 중심이 있을 때만 쓴다 |
| `--limit N` | 건수. 기본 10, 최대 15 |

모든 명령은 `--text`로 사람이 읽는 목록을 출력한다. 좌표는 WGS84이고 **x가 경도, y가 위도**다.

## 키

`KAKAO_REST_API_KEY`가 필요하다. 환경변수를 먼저 보고, 없으면
`~/.config/my-claude-skills/secrets.env`에서 읽는다.

[Kakao Developers](https://developers.kakao.com)에서 애플리케이션을 만들고 **앱 키 > REST API 키**를
`~/.config/my-claude-skills/secrets.env`에 `KAKAO_REST_API_KEY=값` 줄로 직접 추가한다. 키가 든 .env 파일이
있으면 `/jw:setup`에서 가져올 수 있다. 앱 설정에서 **카카오맵** 사용을 켜지 않으면 403이 난다.

## 출력과 종료 코드

기본 출력은 JSON이다.

- `place`: `query`, `center`, `total`, `results[]`(`id`, `name`, `category`, `address`(도로명 우선),
  `lot_address`, `phone`, `x`, `y`, `distance_m`(중심이 있을 때), `url`(카카오맵 상세 페이지)).
- `geocode`: `results[]`(`address`, `road_address`, `building`, `zip`, `x`, `y`).
- `reverse`: `results[]`(`road_address`, `address`, `building`, `zip`). 도로명 주소가 없는 좌표면 `null`이다.

| 종료 코드 | 의미 |
|---|---|
| `0` | 성공. 결과 0건도 포함 |
| `1` | 키 없음, API·네트워크 오류. 메시지는 stderr |
| `2` | 잘못된 명령 인자 |

401은 키 오류, 403은 앱에서 카카오맵이 꺼져 있거나 도메인·IP 제한에 걸린 경우다.

## 한계

- 키워드 검색은 한 번에 최대 15건이다. 페이지 넘김은 지원하지 않는다.
- 영업시간·리뷰·길찾기는 로컬 API에 없다. 필요하면 `url`의 카카오맵 페이지를 안내한다.
- 국내 장소만 다룬다. 자동 재시도는 하지 않는다.
