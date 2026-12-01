// Save as: src/components/BisCheckPanel.tsx
// Needs:   src/lib/waterQuality.ts and src/components/bis-check.css
//
// A manual "reference check" panel: you type (or fill in) a sample's values and compare them
// with the BIS drinking water standard IS 10500:2012. It does not touch your recorded data.

import { useEffect, useMemo, useState } from 'react'
import { ShieldCheck, Volume2, VolumeX } from 'lucide-react'
import { Button, TableWrap } from './ui'
import {
  PARAMS,
  SAMPLES,
  VERDICT_TITLE,
  evaluate,
  explain,
  fmt,
  type EcoliState,
  type Lang,
  type ParamId,
  type Status,
  type WaterReport,
} from '../lib/waterQuality'
import './bis-check.css'

type Latest = Partial<Record<'ph' | 'tds' | 'turbidity' | 'chlorine', number | null>>

const EMPTY = Object.fromEntries(PARAMS.map(p => [p.id, ''])) as Record<ParamId, string>

const STATUS_LABEL: Record<Status, { en: string; hi: string }> = {
  ok: { en: 'OK', hi: 'ठीक' },
  caution: { en: 'Caution', hi: 'सावधानी' },
  fail: { en: 'Fail', hi: 'अनुपयुक्त' },
}

function voiceFor(lang: Lang) {
  const tag = lang === 'hi' ? 'hi-IN' : 'en-IN'
  const prefix = tag.split('-')[0]
  const voices = window.speechSynthesis.getVoices()
  const voice = voices.find(v => v.lang === tag) ?? voices.find(v => v.lang.toLowerCase().startsWith(prefix))
  return { tag, voice }
}

export function BisCheckPanel({ latest }: { latest?: Latest }) {
  const [lang, setLang] = useState<Lang>('en')
  const [inputs, setInputs] = useState<Record<ParamId, string>>(EMPTY)
  const [ecoli, setEcoli] = useState<EcoliState>('not_tested')
  const [report, setReport] = useState<WaterReport | null>(null)
  const [speaking, setSpeaking] = useState(false)
  const [voiceNote, setVoiceNote] = useState('')

  const canSpeak = typeof window !== 'undefined' && 'speechSynthesis' in window
  const explanation = useMemo(() => (report ? explain(report, lang) : null), [report, lang])
  const hasLatest = !!latest && Object.values(latest).some(v => v !== null && v !== undefined)

  useEffect(() => () => { if (canSpeak) window.speechSynthesis.cancel() }, [canSpeak])

  function speak(text: string) {
    if (!canSpeak) return
    const synth = window.speechSynthesis
    synth.cancel()
    const { tag, voice } = voiceFor(lang)
    if (lang === 'hi' && !voice) {
      setVoiceNote('This browser has no Hindi voice installed, so the explanation is shown as text only.')
      setSpeaking(false)
      return
    }
    setVoiceNote('')
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = tag
    if (voice) utterance.voice = voice
    utterance.onstart = () => setSpeaking(true)
    utterance.onend = () => setSpeaking(false)
    utterance.onerror = () => setSpeaking(false)
    synth.speak(utterance)
  }

  function stop() {
    if (canSpeak) window.speechSynthesis.cancel()
    setSpeaking(false)
  }

  function run(values: Partial<Record<ParamId, number>>, ecoliState: EcoliState, speakNow: boolean) {
    const next = evaluate({ values, ecoli: ecoliState })
    setReport(next)
    if (speakNow) speak(explain(next, lang).speech)
  }

  function check() {
    const values: Partial<Record<ParamId, number>> = {}
    for (const p of PARAMS) {
      const raw = inputs[p.id].trim()
      if (raw !== '') values[p.id] = Number(raw) // text such as "abc" becomes NaN and is reported as invalid
    }
    run(values, ecoli, false)
  }

  function loadSample(index: number) {
    const sample = SAMPLES[index]
    const next = { ...EMPTY }
    for (const [id, value] of Object.entries(sample.values)) next[id as ParamId] = String(value)
    setInputs(next)
    setEcoli(sample.ecoli)
    run(sample.values, sample.ecoli, false)
  }

  function fillLatest() {
    if (!latest) return
    const next = { ...EMPTY }
    for (const key of ['ph', 'tds', 'turbidity', 'chlorine'] as const) {
      const value = latest[key]
      if (value !== null && value !== undefined) next[key] = String(value)
    }
    setInputs(next)
    setEcoli('not_tested')
    setReport(null)
  }

  function reset() {
    stop()
    setInputs(EMPTY)
    setEcoli('not_tested')
    setReport(null)
    setVoiceNote('')
  }

  return (
    <section className="panel bis-panel">
      <div className="panel-head">
        <div>
          <h3>Reference check against IS 10500:2012</h3>
          <p>
            Enter a sample&apos;s values to compare them with the BIS drinking water limits. This is a
            manual screening aid and does not change any recorded data.
          </p>
        </div>
        <select className="bis-lang" value={lang} onChange={e => setLang(e.target.value as Lang)} aria-label="Language">
          <option value="en">English</option>
          <option value="hi">हिन्दी</option>
        </select>
      </div>

      <div className="bis-samples">
        <span>Quick fill:</span>
        {hasLatest && (
          <button type="button" className="btn btn-outline btn-sm" onClick={fillLatest}>
            Latest recorded sample
          </button>
        )}
        {SAMPLES.map((sample, index) => (
          <button type="button" className="btn btn-outline btn-sm" key={sample.name} onClick={() => loadSample(index)}>
            Example: {sample.name}
          </button>
        ))}
      </div>

      <div className="bis-grid">
        {PARAMS.map(p => (
          <label className="bis-field" key={p.id}>
            <span>
              {p.label[lang]} {p.unit && <small>({p.unit})</small>}
            </span>
            <input
              type="number"
              step="any"
              inputMode="decimal"
              value={inputs[p.id]}
              onChange={e => setInputs(prev => ({ ...prev, [p.id]: e.target.value }))}
            />
          </label>
        ))}
        <label className="bis-field">
          <span>E. coli (100 mL sample)</span>
          <select value={ecoli} onChange={e => setEcoli(e.target.value as EcoliState)}>
            <option value="not_tested">Not tested</option>
            <option value="not_detected">Not detected</option>
            <option value="detected">Detected</option>
          </select>
        </label>
      </div>

      <div className="bis-actions">
        <Button onClick={check}>Check against IS 10500</Button>
        <button type="button" className="btn btn-outline btn-sm" onClick={reset}>
          Clear
        </button>
      </div>

      {report && (
        <div className="bis-result">
          <div className={`bis-banner bis-${report.verdict}`}>{VERDICT_TITLE[report.verdict][lang]}</div>

          {report.invalid.length > 0 && (
            <ul className="bis-invalid">
              {report.invalid.map(item => (
                <li key={item.id}>{item.message}</li>
              ))}
            </ul>
          )}

          {report.results.length > 0 && (
            <TableWrap>
              <thead>
                <tr>
                  <th>PARAMETER</th>
                  <th>VALUE</th>
                  <th>ACCEPTABLE</th>
                  <th>PERMISSIBLE</th>
                  <th>RESULT</th>
                </tr>
              </thead>
              <tbody>
                {report.results.map(r => (
                  <tr key={r.id}>
                    <td>{r.label[lang]}</td>
                    <td>
                      {fmt(r.value)} {r.unit}
                    </td>
                    <td>{r.acceptableText}</td>
                    <td>{r.permissibleText}</td>
                    <td>
                      <span className={`bis-chip bis-chip-${r.status}`}>{STATUS_LABEL[r.status][lang]}</span>
                    </td>
                  </tr>
                ))}
                {report.ecoli !== 'not_tested' && (
                  <tr>
                    <td>E. coli</td>
                    <td>{report.ecoli === 'detected' ? 'Detected' : 'Not detected'}</td>
                    <td colSpan={2}>Must not be detectable in 100 mL</td>
                    <td>
                      <span className={`bis-chip bis-chip-${report.ecoli === 'detected' ? 'fail' : 'ok'}`}>
                        {STATUS_LABEL[report.ecoli === 'detected' ? 'fail' : 'ok'][lang]}
                      </span>
                    </td>
                  </tr>
                )}
              </tbody>
            </TableWrap>
          )}

          {explanation && (
            <div className="bis-explain">
              <div className="bis-explain-head">
                <strong>Plain-language explanation</strong>
                {canSpeak && (
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={() => (speaking ? stop() : speak(explanation.speech))}
                  >
                    {speaking ? <VolumeX size={14} /> : <Volume2 size={14} />}
                    {speaking ? 'Stop' : 'Read aloud'}
                  </button>
                )}
              </div>
              <p>{explanation.text}</p>
              {voiceNote && <small className="bis-voice-note">{voiceNote}</small>}
            </div>
          )}
        </div>
      )}

      <div className="synthetic-note">
        <ShieldCheck size={14} />
        Limits: IS 10500:2012 (Second Revision) with Amendment No. 2. &quot;Acceptable&quot; is the recommended
        limit; &quot;permissible&quot; applies only when no alternative source exists. Free residual chlorine:
        minimum 0.2 mg/L at the consumer end (0.5 mg/L when protection against viruses is needed); the standard
        lists 1 mg/L in its permissible column. Pesticides, radioactivity and many other parameters are not
        covered. This is a screening aid, not a laboratory certificate.
      </div>
    </section>
  )
}