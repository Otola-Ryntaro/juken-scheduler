# 調査バッチ v1：1つのJSONから3つの確認用ビューを作る

2027年度入試の調査結果を、既存のschool_idとexam_idに対応させて受け取る小さな形式。入力はJSONを1つ、閲覧用出力はschools_overview・exams_2027・check_notesの3つにする。学校・入試・項目・根拠を別々の台帳へ全面移行する必要はない。

この取込スクリプトは **検証と差分提案だけ** を行う。アプリのJSON、区分別データ、HTMLは書き換えない。公式資料を実際に開いたか、書かれた値が正しいかは、出典の該当箇所と提案内容を人が確認する。

## 3校パイロット

| school_id | 学校 | 既存exam_id |
| --- | --- | --- |
| b08 | 本郷 | b08-1, b08-2, b08-3 |
| c23 | 山手学院 | c23-1, c23-p, c23-2 |
| c24 | 市川 | c24-1, c24-2 |

確認期間は2027年1月15日〜2月28日、特に2月1日〜5日の判断に必要な時刻を優先する。出願締切、受付締切、集合、開始・終了、発表、入学手続を別の値として確認する。期間外の出願締切も、対象入試の前提として残す。

[research-003-template.json](examples/research-003-template.json) は **未調査の入力例**。8回のIDだけを既存データに照合し、日付・時刻・費用・出典はコピーしていない。run_id=template-not-researched、所要時間0、空の行事一覧は未着手の印であり、「調査済み」「行事なし」を意味しない。実行時に実際のrun ID・開始終了日時・所要時間へ置き換える。依頼IDはJUKEN-RESEARCH-003。

パイロットの比較元は65350da3ef7e9897519be88339d63d8902ccb78c。UIの変更でブランチのHEADが進んでも、調査中のbaseline_git_shaは変更しない。取込時の現在値とも比較するので、同じ項目が並行して修正されていれば競合として保留できる。

## 入力契約

[JSON Schema](../schemas/research-batch.schema.json) が型と列の正本。v1.0は次の構造を使う。

| 場所 | 必須項目 |
| --- | --- |
| トップ | schema_version, request_id, request_version, run_id, admission_year, baseline_git_sha, started_at, finished_at, schools, exams, check_notes |
| schoolsの1行 | school_id, school_name, official_url, elapsed_minutes, events_elapsed_minutes, events_summary |
| examsの1行 | school_id, exam_id, values, source_url, source_locator, checked_at, unconfirmed_fields |
| check_notesの1行 | school_id, exam_id, field, reason, source_url。statusは省略可（既定値unconfirmed） |

request_versionは1以上の整数。schema_versionは文字列 "1.0"。admission_yearは現在のアプリデータの年度と一致させる。baseline_git_shaは40文字のSHAとし、一般の未照合入力ではnullも許すが、基準を読めなければ値の更新提案を保留する。このパイロットは上記の固定SHAを使う。

started_at・finished_at・checked_atは2026-12-11T14:10:00+09:00のように秒とタイムゾーンを含める。未確認のchecked_atはnull。過去の観測に推測の確認時刻を付けない。開始より前の終了、終了後の確認日時はエラーになる。

### 入試のvalues

| 区分 | フィールド |
| --- | --- |
| 各行に必須（不明ならnull） | date, slot, label, subjects, application_deadline, application_deadline_time, result_date, result_datetime, enrollment_deadline, enrollment_deadline_time |
| 当日の動きに必要な場合 | reception_closes, assembly_time, start_time, end_time, venue_note |
| 別の手続・分納がある場合 | additional_deadlines |
| 時間内に確認できた場合 | fee_jpy, costs |

既存のキー名を使う。dateなどの日付はYYYY-MM-DD、slotは "AM" / "PM" / null。受付締切・集合・開始・終了、出願・手続の時刻はHH:MM。result_datetimeは日本時間のYYYY-MM-DDTHH:MM（秒、末尾の+09:00も可）。午前午後の区分から開始時刻を作らない。

costsに使えるのは既存のentrance_fee_jpy, facility_fee_jpy, first_year_total_jpy, enrollment_payment_jpy, defer_available, defer_deposit_jpy, defer_until, defer_note。今回の優先対象は手続時納入額と延納条件。検定料と入学金・手続時納入額を混ぜない。延納説明はcosts.defer_noteに置く。

**不明はnull。** 空文字、0円、00:00を不明の代わりにしない。0円・午前0時が公式資料に明記されている場合はその値を使える。スクリプトはnullを0や00:00へ変換しない。非nullでも未確定・不一致ならunconfirmed_fieldsとcheck_notesに残す。

source_urlは実際に確認した公式資料、source_locatorは「2027年度募集要項 p.2、第2回の列、出願締切」のような該当箇所。URL、該当箇所、確認日時のいずれかが欠ければ、その入試行の値は確認済み扱いにならない。前年の情報を翌年の日付に置き換えて入力しない。

### 追加締切と条件差

additional_deadlinesは検定料納入、書類必着、延納金、残額納入など、主たる締切だけでは表現できない場合に使う。1項目の形は次のとおり。これは構造の例で、学校の実情報ではない。

    {
      "id": "deferred_balance",
      "label": "延納時の残額納入",
      "date": null,
      "time": null,
      "condition": "延納を選択した場合",
      "source_url": null,
      "source_locator": null,
      "checked_at": null,
      "status": "unconfirmed"
    }

idは日付を含めず、同じ意味の締切で維持する。statusはconfirmed, unconfirmed, conflictのいずれか。noteは任意。資料が入試行とは異なる場合もあるので、項目ごとに出典を付ける。日付だけ分かる場合はtimeをnullのままにする。

variantsは集合区分などの **実際の条件差が公式に示される時だけ** 追加する。各要素はcondition, values, source_url, source_locator, checked_at, unconfirmed_fields。valuesには差のある項目だけを書けばよい。入試回を勝手に増やさない。対応が曖昧ならcheck_notesへ残す。v1はvariantsを確認用CSVに残し、条件によって変わる共通フィールドの自動的な確認済み扱いを保留する。

### 行事の要約

events_summaryの要素は8項目だけにする。

kind, title, date_text, reference_year, public_access, reservation_required, official_url, checked_at

パイロットではkindにbriefing / festivalを使う。kindとpublic_accessは固定enumではなく、public_accessは「受験生と保護者・予約制」など公開条件の原文を残す文字列。分からなければnull。reservation_requiredはtrue / false / null。reference_yearは参照した行事の対象年で、入学年度とは分ける。日時未発表・前年参考などはdate_textとcheck_notesで区別する。空配列は発見0件を示すだけで、開催しないとの確定判断には使わない。

時間の目安は1校の主要調査10〜15分、上限20分。elapsed_minutesはこの主要調査、events_elapsed_minutesは別枠の行事確認（上限2分）。3校と受渡し準備の全体は90分を上限とする。超過はwarningにし、実測時間を丸めて上限に合わせたり、途中成果を無効にしたりしない。

## 実行方法

Python標準ライブラリだけで動く。ネットワーク取得や追加パッケージのインストールは行わない。

    # 既存8回の未調査テンプレートを新しく作る
    python3 scripts/import_research_batch.py \
      --template b08 c23 c24 \
      --request-id JUKEN-RESEARCH-003 --request-version 1 \
      --baseline-sha 65350da3ef7e9897519be88339d63d8902ccb78c \
      --out /tmp/juken-research-input

    # 調査JSONを検証し、3ビューと提案を作る
    python3 scripts/import_research_batch.py \
      /tmp/juken-research-input/research-batch.json \
      --out /tmp/juken-research-review

    # 回帰テスト
    python3 -m unittest discover -s tests -p 'test_research_batch.py' -v

出力先に次の4ファイルを作る。3つのCSVはUTF-8 BOM付き。配列はJSON文字列として1セルに保持する。Sheets等へ取り込む際はIDと日付・時刻をプレーンテキストとして扱う。

| ファイル | 内容 |
| --- | --- |
| schools_overview.csv | 1校1行。公式URL、実測時間、入試件数、行事要約、要確認件数 |
| exams_2027.csv | school_id + exam_idにつき1行。必須値、追加した任意値、出典、未確認フィールド、条件差 |
| check_notes.csv | 入力の要確認と、取込時に見つかった未確認・競合・時間超過 |
| proposed-patches.json | 入試ごとの変更前後と、提案するresearch_verification |

JSONの形式、未知のID、重複行、不正な日付・時刻、年度違い、時系列の逆転は終了コード2で止める。基準未取得、出典不足、値の競合、時間超過は確認用出力に残し、他の有効な項目の検証を続ける。正常な検証は0。既存の入力ファイルとアプリデータを出力先に指定して上書きする操作は拒否する。

## 変更提案の読み方

既存アプリ値と基準SHAの値が同じなら、根拠のそろった新値を変更候補にする。現在値が新値と同じ場合は変更行を作らず、その項目の再確認として扱う。現在値が基準とも新値とも違えば競合であり、変更も確認済み扱いも保留する。

null、未確認、競合で既存値を消さない。costsは項目単位、additional_deadlinesはIDで既存項目を維持して併合し、nullで日付・時刻を消さない。追加締切のリストが基準から並行更新されていた場合は、リストの差分を保留する。削除・廃止の反映はこのdry-runに自動判断させない。

各入試の提案には、次の形のresearch_verificationが付く。

    {
      "admission_year": 2027,
      "source_url": null,
      "checked_at": null,
      "fields": [],
      "unconfirmed_fields": ["start_time", "end_time"]
    }

fieldsに入るのは、この入力で非null値・根拠・基準照合がそろった項目だけ。値が前から同じだった項目も、今回確認できれば含む。unconfirmed_fieldsは今回の不確実性であり、アプリ上の既存値を残しても確認済みと誤認しないために使う。provisional:falseだけで全時刻を確認済みにはしない。

通常のフィールドはstart_time、費用はcosts.enrollment_payment_jpyのようなドット形式。追加締切はadditional_deadlines.deferred_balance.dateと.timeを個別に持ち、リスト全体を一括して確認済みにはしない。costsのような親フィールドが未確認なら、その子も確認済みとして利用しない。

提案を採用する際は、changesの対象値とresearch_verificationを同じレビューでアプリへ反映する。追加資料の採用前にCSVだけを直接公開データへ流し込まない。単一のJSONから何度でも同じ確認用ビューを生成できるので、修正は入力JSONに集約する。
