import { FlaskConical, Gauge, Info, ShieldCheck, Target, Timer } from 'lucide-react'
import { MetricCard, SectionHeading, StatusBadge, TableWrap } from '../components/ui'

// Numbers only. Source: offline experiment det-sewer-001 evaluated once on a locked, leakage-checked test split.
// No images, labels, crops, screenshots or weights from the source dataset are shown or shipped here.
const classRows = [
  { name: 'Disconnect', ap50: 0.806, ap5095: 0.676, precision: 0.710, recall: 0.802 },
  { name: 'Deposition', ap50: 0.759, ap5095: 0.370, precision: 0.761, recall: 0.727 },
  { name: 'Misalignment', ap50: 0.585, ap5095: 0.334, precision: 0.603, recall: 0.539 },
  { name: 'Obstacle', ap50: 0.518, ap5095: 0.238, precision: 0.608, recall: 0.500 },
  { name: 'Rupture', ap50: 0.470, ap5095: 0.220, precision: 0.622, recall: 0.447 },
  { name: 'Deformation', ap50: 0.456, ap5095: 0.168, precision: 0.559, recall: 0.432 },
]
const leakRows = [
  { name: 'Area prior only', auc: 0.7132, within: 0.5, ap: 0.4439, precision: 0.4444, recall: 0.4485 },
  { name: 'Area + report history', auc: 0.7336, within: 0.585, ap: 0.4819, precision: 0.5, recall: 0.4182 },
  { name: 'Flow only', auc: 0.7011, within: 0.583, ap: 0.4878, precision: 0.4637, recall: 0.503 },
  { name: 'Flow + history + area', auc: 0.7425, within: 0.61, ap: 0.5301, precision: 0.5016, recall: 0.4788 },
]
const familyRows = [
  { name: 'Gradient boosting (sklearn)', auc: 0.7388, within: 0.611, ap: 0.5244 },
  { name: 'Random Forest', auc: 0.7448, within: 0.589, ap: 0.5109 },
  { name: 'XGBoost', auc: 0.745, within: 0.627, ap: 0.5261 },
]
const battledimRows = [
  { name: 'Random Forest (compact features)', auc: 0.505, low: 0.388, high: 0.609, ap: 0.181, caught: '6/19', luck: '7.1' },
  { name: 'XGBoost (compact, chosen by CV)', auc: 0.502, low: 0.398, high: 0.607, ap: 0.171, caught: '5/19', luck: '6.2' },
  { name: 'Baseline: pressure level shift', auc: 0.519, low: 0.432, high: 0.619, ap: 0.168, caught: '6/19', luck: '6.1' },
  { name: 'Baseline: inflow level shift', auc: 0.501, low: 0.407, high: 0.590, ap: 0.203, caught: '4/19', luck: '5.8' },
]
const fmt = (value: number) => value.toFixed(3)

export function ResearchResultsPage() {
  return <div className="page-stack">
    <SectionHeading title="AI research results" subtitle="Offline research tracks: leak risk on real Cyprus data, a simulated benchmark (negative result) and sewer-CCTV detection. Research evidence only." action={<StatusBadge>Unapproved research candidate</StatusBadge>} />
    <div className="ai-notice"><span className="ai-notice-icon"><FlaskConical size={20} /></span><span><strong>Not connected to this application</strong><small>This model is not used for complaints, assignments or any operational decision. The application remains in prediction-free demo mode. The leak-risk track used a Cyprus network and the detector used sewer CCTV footage; neither is evidence about Delhi's drinking-water network.</small></span><StatusBadge>Not production</StatusBadge></div>
    <SectionHeading title="Track 1: water-network leak risk" subtitle="Real DMA flow and verified repair reports (Cyprus, CC BY 4.0). Predicts a Medium/High leak repair in the next 2 days." />
    <div className="panel">
      <div className="panel-head"><div><h3>Test results (1,098 area-days, 30% positive)</h3><p>Chronological split with purge gaps · test evaluated once · gradient boosting</p></div></div>
      <TableWrap>
        <thead><tr><th>MODEL</th><th>POOLED AUC</th><th>WITHIN-AREA AUC</th><th>AVG PRECISION</th><th>ALERT PRECISION</th><th>ALERT RECALL</th></tr></thead>
        <tbody>{leakRows.map(row => <tr key={row.name}><td className="primary-cell">{row.name}</td><td>{fmt(row.auc)}</td><td>{fmt(row.within)}</td><td>{fmt(row.ap)}</td><td>{fmt(row.precision)}</td><td>{fmt(row.recall)}</td></tr>)}</tbody>
      </TableWrap>
    </div>
    <div className="panel"><div className="panel-head"><div><h3>Reading the leak-risk results</h3><p>Chance is 0.500 AUC</p></div></div>
      <ul className="insight-detail" style={{ margin: 0, lineHeight: 1.8 }}>
        <li>Most of the pooled score comes from knowing which district it is (area prior alone: 0.713).</li>
        <li>Within an area, flow alone ranks risk at about 0.58 AUC, similar to recent repair-report history; combined about 0.61. Real but weak signal, inconsistent across areas.</li>
        <li>Labels are repair reports, not leak start times. One network, one country; not validated for Delhi.</li>
      </ul></div>
    <div className="panel">
      <div className="panel-head"><div><h3>Model families on the same split (secondary comparison)</h3><p>Flow + history + area features · mean of 5 seeds · all rows shown</p></div></div>
      <TableWrap>
        <thead><tr><th>MODEL</th><th>POOLED AUC</th><th>WITHIN-AREA AUC</th><th>AVG PRECISION</th></tr></thead>
        <tbody>{familyRows.map(row => <tr key={row.name}><td className="primary-cell">{row.name}</td><td>{fmt(row.auc)}</td><td>{fmt(row.within)}</td><td>{fmt(row.ap)}</td></tr>)}</tbody>
      </TableWrap>
      <p className="synthetic-note">The three families are within noise of each other; the signal is weak and the data limited.</p>
    </div>
    <SectionHeading title="Track 3: BattLeDIM benchmark (simulated network)" subtitle="Detecting new leaks on a simulated network: a documented negative result." />
    <div className="panel">
      <div className="panel-head"><div><h3>2019 test: 365 days, 19 new leaks, base rate 15.6%</h3><p>Trained on 2018 (14 leaks) · thresholds fixed before testing · no skill beyond chance</p></div></div>
      <TableWrap>
        <thead><tr><th>METHOD</th><th>AUC</th><th>95% CI</th><th>AVG PRECISION</th><th>LEAKS CAUGHT</th><th>CAUGHT BY LUCK</th></tr></thead>
        <tbody>{battledimRows.map(row => <tr key={row.name}><td className="primary-cell">{row.name}</td><td>{fmt(row.auc)}</td><td>{row.low.toFixed(3)} to {row.high.toFixed(3)}</td><td>{fmt(row.ap)}</td><td>{row.caught}</td><td>{row.luck}</td></tr>)}</tbody>
      </TableWrap>
    </div>
    <div className="panel"><div className="panel-head"><div><h3>Why this is reported, not hidden</h3><p>Diagnosed on the 2018 training year only</p></div></div>
      <ul className="insight-detail" style={{ margin: 0, lineHeight: 1.8 }}>
        <li>Every interval includes 0.5, and untrained rules do as well as Random Forest and XGBoost.</li>
        <li>Only 3 of 6 abrupt and 1 to 2 of 8 incipient leaks rise above twice the normal noise at daily resolution; concurrent repairs confound the labels.</li>
        <li>Models learned something inside 2018 (cross-validated AUC about 0.7) that did not carry into 2019, a different regime. Simulated data; says nothing about Delhi.</li>
      </ul></div>
    <SectionHeading title="Track 4: sewer-CCTV defect detection" subtitle="Separate research experiment (det-sewer-001). Different domain from drinking-water supply." />
    <div className="metric-grid">
      <MetricCard label="mAP50 (test)" value={fmt(0.599)} icon={<Target size={19} />} footnote="3,336 held-out images" />
      <MetricCard label="mAP50-95 (test)" value={fmt(0.335)} icon={<Gauge size={19} />} iconClass="blue" footnote="Stricter localisation" />
      <MetricCard label="Mean precision / recall" value="0.644 / 0.574" icon={<ShieldCheck size={19} />} iconClass="green" footnote="At best-F1 confidence" />
      <MetricCard label="Latency (GPU, batch 1)" value="16.2 ms" icon={<Timer size={19} />} iconClass="amber" footnote="p95 22.7 ms · 6.5 MB model" />
    </div>
    <div className="panel">
      <div className="panel-head"><div><h3>Per-class results (test split)</h3><p>YOLOv8n · six source classes preserved · evaluated once</p></div></div>
      <TableWrap>
        <thead><tr><th>CLASS</th><th>AP50</th><th>AP50-95</th><th>PRECISION</th><th>RECALL</th><th>STRENGTH</th></tr></thead>
        <tbody>{classRows.map(row => <tr key={row.name}><td className="primary-cell">{row.name}</td><td>{fmt(row.ap50)}</td><td>{fmt(row.ap5095)}</td><td>{fmt(row.precision)}</td><td>{fmt(row.recall)}</td><td><StatusBadge>{row.ap50 >= 0.7 ? 'Stronger' : row.ap50 >= 0.55 ? 'Moderate' : 'Weak'}</StatusBadge></td></tr>)}</tbody>
      </TableWrap>
    </div>
    <div className="content-grid content-grid-two">
      <div className="panel"><div className="panel-head"><div><h3>How it was evaluated</h3><p>Method, in brief</p></div></div>
        <ul className="insight-detail" style={{ margin: 0, lineHeight: 1.8 }}>
          <li>22,120 images grouped into 5,245 duplicate/augmentation families before splitting.</li>
          <li>Whole families assigned to train, validation or test (about 70/15/15); zero cross-split leakage across 20,463 relationship checks.</li>
          <li>The test split was evaluated exactly once after the checkpoint was chosen on validation.</li>
        </ul></div>
      <div className="panel"><div className="panel-head"><div><h3>Limitations</h3><p>Read before citing any number</p></div></div>
        <ul className="insight-detail" style={{ margin: 0, lineHeight: 1.8 }}>
          <li>Groups are inferred, not true capture sessions, so scores may be optimistic.</li>
          <li>Roughly half of objects in the weaker classes are missed or mislabelled at a 0.25 confidence threshold.</li>
          <li>Single dataset and domain; no external validation or human review of errors.</li>
        </ul></div>
    </div>
    <div className="synthetic-note"><Info size={14} />Private, non-commercial academic experiment. Source imagery, labels and model weights are not published or shown.</div>
  </div>
}
