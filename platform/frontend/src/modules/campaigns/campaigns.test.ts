// 캠페인 작업대의 순수 셈 시험 — CSV · JSON 매니페스트 · 짝 표 · 자리 읽기와 설정 폼(바뀐 구역만 · 검사 · 지우는 길 없음 · 서버 오류 나누기) · 지도 그림 파일 이름
import { AxiosError, AxiosHeaders } from 'axios'
import { describe, expect, it } from 'vitest'
import type { CampaignSettings } from './api'
import { mapFileName } from './labels'
import { parseCsv, parseManifest, parsePartMap, parseSites } from './parse'
import { emptyCriterion, fromSettings, planPatch, sectionsOfError } from './settingsForm'

describe('parseCsv', () => {
  it('따옴표 안 쉼표 · 줄바꿈 · "" · BOM · CRLF 를 읽고 빈 줄은 뺀다(줄 번호는 원래 행)', () => {
    const rows = parseCsv('﻿a,b\r\n"x, y","say ""hi"""\r\n\r\n"two\nlines",3\n')
    expect(rows).toEqual([[1, ['a', 'b']], [2, ['x, y', 'say "hi"']], [4, ['two\nlines', '3']]])
  })
})

describe('parseManifest', () => {
  it('CSV — 점 머리는 안쪽 칸, 꼴(수 · 참거짓 · 목록)을 맞추고 빈 칸은 보내지 않는다', () => {
    const p = parseManifest('run_key,doe,pitch,health.normal_termination,health.energy_ratio_max,extraction.fields_extracted,provenance.wrapper_name\n'
      + 'stcx:1:p0,7,30,true,1.01,stress;strain,KC\nstcx:1:p1,,,,,,\n')
    expect(p.errors).toEqual([])
    expect(p.format).toBe('csv')
    expect(p.rows).toEqual([
      { run_key: 'stcx:1:p0', doe: '7', pitch: 30, health: { normal_termination: true, energy_ratio_max: 1.01 },
        extraction: { fields_extracted: ['stress', 'strain'] }, provenance: { wrapper_name: 'KC' } },
      { run_key: 'stcx:1:p1' },
    ])
  })
  it('CSV — 빈 run_key · 빈칸 든 열쇠 · 겹친 열쇠 · 수 아닌 값 · run_key 칸 없음을 줄 번호와 함께 말한다', () => {
    expect(parseManifest('run_key,pitch\n,1\na b,2\nk,x\nk,3\n').errors).toEqual([
      '4행 pitch: 수가 아닙니다(「x」)', '2행: run_key 가 비었습니다', '3행: run_key 「a b」 에 빈칸 · 제어 문자가 있습니다',
      '5행: run_key 「k」 가 4행에도 있습니다 — 한 번에 같은 런은 하나',
    ])
    expect(parseManifest('doe\n1\n').errors).toContain('머리 줄에 run_key 칸이 없습니다')
  })
  it('JSON — 배열과 {runs} 를 받고 안쪽 목록(impacts)은 그대로', () => {
    const p = parseManifest(JSON.stringify({ runs: [{ run_key: 'a', impacts: [{ index: 1, t_start_ms: 0 }] }] }))
    expect(p.errors).toEqual([])
    expect(p.rows[0].impacts).toEqual([{ index: 1, t_start_ms: 0 }])
    expect(parseManifest('[{"doe": 1}]').errors).toEqual(['1번째 런: run_key 가 비었습니다'])
    expect(parseManifest('{"x": 1}').errors[0]).toMatch(/\{"runs": \[\.\.\.\]\}/)
  })
})

describe('parsePartMap · parseSites', () => {
  it('짝 표 — 근거 없음 · 양쪽 다 없음 · 자카드 범위를 거른다', () => {
    const p = parsePartMap('a_pid,b_pid,basis,title_token_jaccard\n1,2,geometry,0.5\n,,name,\n3,,,1.5\n')
    expect(p.rows).toHaveLength(3)
    expect(p.errors).toEqual(['3행: a_pid · b_pid 가운데 하나는 있어야 합니다', '4행: basis(짝 근거)가 비었습니다 — name 뿐인 짝은 비교에 쓰지 않습니다',
      '4행: title_token_jaccard 는 0 ~ 1'])
    const j = parsePartMap('{"from_model": "A", "rows": [{"a_pid": 1, "b_pid": 2, "basis": "geometry"}]}')
    expect(j.errors).toEqual([])
    expect(j.extra).toEqual({ from_model: 'A' })
  })
  it('자리 — CSV 의 impactor.* · footprint.measured, 겹친 site_id · 틀린 면', () => {
    const p = parseSites('site_id,face,x_mm,footprint.measured\nT1,TOP,1.5,true\nT1,SIDE,,\n')
    expect(p.rows[0]).toEqual({ site_id: 'T1', face: 'TOP', x_mm: 1.5, footprint: { measured: true } })
    expect(p.errors).toEqual(['3행: site_id 「T1」 가 둘입니다', '3행: face 는 TOP · BOT 가운데 하나'])
  })
})

const SETTINGS: CampaignSettings = {
  campaign_id: 'C1',
  sections: ['health_thresholds', 'required_extractions', 'part_groups', 'criteria', 'sites', 'pair_rule', 'frame_offset'],
  health_thresholds: {
    values: { energy_ratio_max: 1.05, hg_over_ie_max: 0.15, added_mass_pct_max: 0.5, ke0_rel_tol: 0.1, contact_energy_min_mJ: -100 },
    ref: 'thr-x', changed: ['hg_over_ie_max'],
    defaults: { energy_ratio_max: 1.05, hg_over_ie_max: 0.1, added_mass_pct_max: 0.5, ke0_rel_tol: 0.1, contact_energy_min_mJ: -100 },
  },
  required_extractions: [{ field: 'stress', parts: [1, 3], states: 'all' }],
  part_groups: [{ group_key: 'front', label: '앞', part_ids: [1, 2], part_key: null }],
  criteria: [{ part_id: null, group_key: 'front', failure_mode: null, metric_axis: 'von_mises', criterion_value: 900, unit: 'MPa',
               source_platform: null, source_record_id: null, version: null }],
  sites: [{ site_id: 'T1', face: 'TOP', metrics: [] }],
  pair_rule: { metrics: [{ metric: 'peak_stress', group_key: null, max_diff_pct: 3 }], rank_corr_min: 0.9, max_failed_pairs: 2 },
  frame_offset: { dx: 1, dy: 2, dz: 3, source: null },
}

describe('settings form', () => {
  it('손대지 않으면 보낼 구역이 없다', () => {
    expect(planPatch(fromSettings(SETTINGS), SETTINGS)).toEqual({ body: {}, dirty: [], errors: {} })
  })
  it('바꾼 구역만 저장 꼴로 — 기준값의 단위는 지표 축에서, 파트 목록은 정렬 · 겹침 없이', () => {
    const f = fromSettings(SETTINGS)
    f.criteria = [{ ...emptyCriterion(), key: 'front', criterion_value: '500', metric_axis: 'board_strain_ue' }]
    f.groups[0].part_ids = '3, 1, 1'
    const p = planPatch(f, SETTINGS)
    expect(p.errors).toEqual({})
    expect(p.dirty).toEqual(['part_groups', 'criteria'])
    expect(p.body.part_groups?.[0].part_ids).toEqual([1, 3])
    expect(p.body.criteria?.[0]).toMatchObject({ group_key: 'front', part_id: null, metric_axis: 'board_strain_ue', unit: 'µε', criterion_value: 500 })
  })
  it('틀린 칸은 그 구역에 말하고 보내지 않는다 — 쌍 규칙 · 이동값은 지우는 길이 없다', () => {
    const f = fromSettings(SETTINGS)
    f.thresholds.energy_ratio_max = '0'
    f.groups.push({ group_key: 'front', label: '', part_ids: '', part_key: '' })
    f.pair.metrics = []
    f.offset = { dx: '', dy: '', dz: '', source: '' }
    const p = planPatch(f, SETTINGS)
    expect(p.dirty).toEqual([])
    expect(p.errors.health_thresholds).toEqual(['에너지비 상한: 0 보다 커야 합니다'])
    expect(p.errors.part_groups).toEqual(['2번째 무리: 무리 키 「front」 가 둘입니다', '2번째 무리: 파트 id 를 하나 이상(양의 정수 · 쉼표로)'])
    expect(p.errors.pair_rule?.[0]).toMatch(/지울 수 없습니다/)
    expect(p.errors.frame_offset?.[0]).toMatch(/지울 수 없습니다/)
  })
  it('기준값 · 쌍 규칙의 무리는 정한 무리 가운데 또는 all — all 은 무리를 정해도 모든 파트(사용자 결정 12-04)', () => {
    const f = fromSettings(SETTINGS)
    f.criteria = [{ ...emptyCriterion(), key: 'all', criterion_value: '900' }, { ...emptyCriterion(), key: 'pcb', criterion_value: '1' }]
    f.pair.metrics[0].group_key = 'pcb'
    const p = planPatch(f, SETTINGS)
    expect(p.errors.criteria).toEqual(['2번째 기준: 무리 「pcb」 가 부품 무리에 없습니다 — 정한 무리: front · all 은 모든 파트'])
    expect(p.errors.pair_rule).toEqual(['1번째 지표: 무리 「pcb」 가 부품 무리에 없습니다 — 정한 무리: front · all 은 모든 파트'])
    f.criteria = [f.criteria[0]]
    f.pair.metrics[0].group_key = 'all'
    const q = planPatch(f, SETTINGS)
    expect(q.errors).toEqual({})
    expect(q.dirty).toEqual(['criteria', 'pair_rule'])
    expect(q.body.criteria?.[0]).toMatchObject({ group_key: 'all', part_id: null, criterion_value: 900 })
    f.criteria[0].key = 'ALL'                                     // 대소문자 없이 모든 파트(사용자 결정 12-04)
    f.pair.metrics[0].group_key = 'All'
    expect(planPatch(f, SETTINGS).errors).toEqual({})
    f.criteria[0].key = 'all'
    f.groups = []
    f.criteria.push({ ...emptyCriterion(), key: 'pcb', criterion_value: '1' })
    expect(planPatch(f, SETTINGS).errors.criteria).toEqual(['2번째 기준: 무리 「pcb」 가 부품 무리에 없습니다 — all 은 모든 파트'])
  })
  it('무리 키 all 은 못 쓴다 — 대소문자 무관 · all 을 품은 이름은 된다(사용자 결정 12-04)', () => {
    const f = fromSettings(SETTINGS)
    for (const key of ['all', 'ALL', 'All']) {
      f.groups = [{ group_key: key, label: '', part_ids: '1', part_key: '' }]
      expect(planPatch(f, SETTINGS).errors.part_groups).toEqual([`1번째 무리: 무리 키 「${key}」 은 쓸 수 없습니다 — all 은 늘 모든 파트입니다(대소문자 무관)`])
    }
    f.groups = ['front', 'allx', 'overall'].map((k, i) => ({ group_key: k, label: '', part_ids: String(i + 1), part_key: '' }))
    const p = planPatch(f, SETTINGS)
    expect(p.errors).toEqual({})
    expect(p.body.part_groups?.map((g) => g.group_key)).toEqual(['front', 'allx', 'overall'])
  })
  it('서버 422 를 구역으로 — loc 머리 · 글의 열쇠말', () => {
    const res = (data: unknown) => new AxiosError('x', '422', undefined, undefined,
      { status: 422, statusText: '', headers: {}, config: { headers: new AxiosHeaders() }, data })
    expect(sectionsOfError(res({ success: false, message: '요청 형식', errors: [{ loc: ['body', 'criteria', 0, 'unit'], msg: 'bad', type: 'value_error' }] })))
      .toEqual({ criteria: ['criteria.0.unit: bad'] })
    expect(sectionsOfError(res({ success: false, message: '같은 site_id 가 둘 이상입니다 — A', errors: null })))
      .toEqual({ sites: ['같은 site_id 가 둘 이상입니다 — A'] })
  })
})

describe('CSV 머리 — 원형 오염(검토 12-04)', () => {
  it('__proto__ · constructor · prototype 마디는 칸 이름으로 받지 않고 말한다 — 모든 객체에 값을 심지 않는다', () => {
    const p = parseManifest('run_key,__proto__.polluted,constructor.prototype.x,health.energy_ratio_max\nk1,yes,1,1.01\n')
    expect(p.errors).toContain('머리 줄의 칸 이름으로 쓸 수 없습니다 — __proto__.polluted, constructor.prototype.x(__proto__ · constructor · prototype 마디)')
    expect(({} as Record<string, unknown>).polluted).toBeUndefined()
    expect(({} as Record<string, unknown>).x).toBeUndefined()
    expect(p.rows[0]).toEqual({ run_key: 'k1', health: { energy_ratio_max: 1.01 } })
  })
})

describe('mapFileName — 지도 그림을 내려받을 이름(사용자 결정 12-13 Q2 · 사람이 알아볼 이름)', () => {
  it('캠페인 · 지도 종류 · 지표를 _ 로 잇고 .svg — 빈칸 · 파일 이름에 못 쓰는 글자는 _ 로, 빈 조각은 뺀다', () => {
    expect(mapFileName(['E2E 캠페인 ab12', '구면위험도', 'peak_stress', ''])).toBe('E2E_캠페인_ab12_구면위험도_peak_stress.svg')
    expect(mapFileName(['a/b:c*?"<>|d', '부분충격자리', 'max_ratio', null])).toBe('a_b_c_d_부분충격자리_max_ratio.svg')
    expect(mapFileName([' .숨김. ', '구면위험도', undefined])).toBe('숨김_구면위험도.svg')
  })
})
