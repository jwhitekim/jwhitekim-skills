# 네이버 검색 (naver.py)

`<스킬 폴더>`는 [SKILL.md](../SKILL.md)의 "도구 고르기"에 적힌 실제 경로로 바꿔 실행한다.

WebSearch는 미국 기준이라 한국어 자료에 약하다. 네이버 검색 Open API로 국내
블로그·뉴스·카페·지식iN·웹문서를 찾아 보완한다.

## 실행

Python 3 표준 라이브러리만 쓴다.

```bash
python3 <스킬 폴더>/scripts/naver.py "제주 대중교통 여행"
python3 <스킬 폴더>/scripts/naver.py "전기차 보조금" --type news --sort date --limit 5 --text
python3 <스킬 폴더>/scripts/naver.py "전세 계약 주의사항" --type cafe,kin
```

| 옵션 | 동작 |
|---|---|
| `--type` | `blog`, `news`, `cafe`, `kin`(지식iN), `web`(웹문서). 쉼표로 여러 개. 기본 `blog,news,web` |
| `--limit N` | 종류별 건수. 기본 10, 1~100 |
| `--start N` | 시작 위치. 기본 1, 최대 1000 |
| `--sort sim\|date\|point` | 기본 `sim`(정확도순). `date`는 최신순, `point`는 평점순(지식iN만) |
| `--text` | JSON 대신 사람이 읽는 목록으로 출력 |

웹문서는 정렬 옵션이 없어 `--sort`를 무시한다. 지식iN이 아닌 종류에 `point`를 주면
`sim`으로 검색한다.

## 키

`NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`이 모두 필요하다. 환경변수를 먼저 보고, 없으면
`~/.config/my-claude-skills/secrets.env`에서 읽는다.

웹 Claude Code에는 이 파일이 없다. 클라우드 환경 설정의 **Network secrets**에 아래 두 개를 등록하면, 스크립트가 키 없이
보낸 요청에 Anthropic의 프록시가 키를 붙인다. Claude와 스크립트는 키 값을 보지 못한다. 채팅으로 키를 받지 않는다.

| 허용 호스트 | 헤더 이름 | 값 |
|---|---|---|
| `naverapihub.apigw.ntruss.com` | `X-NCP-APIGW-API-KEY-ID` | Client ID |
| `naverapihub.apigw.ntruss.com` | `X-NCP-APIGW-API-KEY` | Client Secret |

한 호스트에 두 개가 함께 붙는지는 아직 웹에서 확인하지 못했다. 하나만 붙으면 Client ID는 환경변수 `NAVER_CLIENT_ID`로,
Secret은 Network secrets로 나눠 넣는다. 401이나 403이 나오면 이 등록부터 확인한다.

검색 API는 네이버 개발자센터에서 네이버 클라우드 플랫폼의 NAVER API HUB로 옮겨졌다.
개발자센터 키로는 인증에 실패한다. 발급은 네이버 클라우드 콘솔의 **Application Services >
NAVER API HUB > Application**에서 앱을 등록하고 검색 API를 고른다
([공식 안내](https://api.ncloud-docs.com/docs/naver-api-hub-overview)). 받은 Client ID와
Client Secret을 `~/.config/my-claude-skills/secrets.env`에 `NAVER_CLIENT_SECRET=값` 줄로 직접 추가한다. 키가 든 .env 파일이 있으면 `/jw:setup`에서 그 경로를 알려 가져올 수 있다.

## 사용 순서

1. 한국어 검색어로 후보를 찾는다. 최신 이슈는 `--sort date`, 필요하면 종류를 좁힌다.
2. 내용 확인이 필요한 링크는 원문을 읽는다. 뉴스는 `original_link`(언론사 원문)를 먼저
   읽는다. 블로그·카페가 로그인이나 iframe 때문에 WebFetch로 안 열리면
   `agent-browser` 스킬을 쓴다.
3. 원문에서 확인한 내용에 출처 링크와 날짜를 붙여 답한다. `description`은 요약 일부라
   이것만으로 사실을 단정하지 않는다. 원문을 못 읽었으면 그 한계를 밝힌다.

위 순서는 검색 한 가지만 부탁받았을 때의 것이다. 주제·기업 조사, 토론, 동향 보고에서는 뉴스 기사를 열거나 요약하지 않고
제목·날짜·링크만 쓴다. 이유는 [동향 안내의 검증](trends.md#검증)에 있다.

## 출력과 종료 코드

기본 출력은 JSON이다.

- 최상위: `query`, `groups`(종류별 결과).
- 그룹: `type`, `total`(전체 결과 수), `results`.
- 결과: `type`, `title`, `link`, `original_link`, `description`, `date`, `source`(블로그명·카페명).
  `<b>` 태그와 HTML 엔티티는 지운다. 날짜는 뉴스는 ISO 형식(변환에 실패하면 원래 문자열),
  블로그는 `YYYY-MM-DD`이고, 없으면 `null`이다.

| 종료 코드 | 의미 |
|---|---|
| `0` | 성공. 결과 0건도 포함 |
| `1` | 키 없음, API·네트워크 오류. 메시지는 stderr |
| `2` | 잘못된 명령 인자 |

API 오류 메시지에는 HTTP 상태와, 응답에 있으면 네이버 오류 코드가 붙는다. 400은 요청 값 오류(`SE01`~`SE04`, `SE06`),
404는 없는 검색 종류(`SE05`), 500은 서버 오류(`SE99`)다. 401은 인증 실패라 키를 확인한다. 여러 종류 중 하나라도
실패하면 다른 종류의 결과도 출력하지 않는다.

## 한계

- 하루 호출 한도는 25,000회다. 종류마다 한 번씩 호출하므로 기본 실행은 3회를 쓴다.
- 스크립트는 검색 결과만 반환한다. 원문을 가져오지 않고, 자동 재시도도 하지 않는다.
- 광고성 글이나 개인 경험이 섞일 수 있다. 원문의 작성 시점과 근거를 확인한다.
- 검색어에 `-단어`를 붙여도 제외되지 않는다. 뉴스 검색에서 `휴머노이드 -주가`와 `휴머노이드 주가`의 결과 수가 같았다(2026-12-25 시험).
  큰따옴표로 묶으면 결과가 줄었다(`로봇 학습 데이터` 93,259건 → 2,070건). 뺄 내용은 결과를 받은 뒤 거른다.
