import { Component, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import type { ErrorInfo, ReactNode } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { OrbitControls, useAnimations, useGLTF } from '@react-three/drei'
import * as THREE from 'three'
import { Activity, Bot, Mic, MicOff, Send, Sparkles, Volume2, VolumeX, Waves } from 'lucide-react'
import { Link } from 'react-router-dom'
import './assistant.css'

type Language = 'en' | 'hi'
type ChatMessage = { role: 'assistant' | 'citizen'; text: string }
type SpeechResult = { isFinal: boolean; results: ArrayLike<ArrayLike<{ transcript: string }>> }
type SpeechRecognitionLike = { lang: string; continuous: boolean; interimResults: boolean; onresult: ((event: SpeechResult) => void) | null; onerror: (() => void) | null; onend: (() => void) | null; start(): void; stop(): void }
type SpeechWindow = Window & { SpeechRecognition?: new () => SpeechRecognitionLike; webkitSpeechRecognition?: new () => SpeechRecognitionLike }

const copy = {
  en: { welcome: 'Namaste! I am JalSaathi. I can guide you through citizen water services, explain common infrastructure issues, and share water conservation tips. How can I help?', title: 'JalSaathi virtual assistant', subtitle: 'Your guide to water services, in English and Hindi.', placeholder: 'Ask about reporting, tracking, or conservation…', send: 'Send', listen: 'Speak your question', stop: 'Stop listening', speak: 'Read responses aloud', mute: 'Stop spoken response', gesture: 'Play nod animation', listening: 'Listening…', typing: 'Ask a question or choose a topic below.', modelMissing: 'Model unavailable at /models/jalrakshak_avatar.glb.', modelReady: '3D avatar loaded. Idle, Nod, and Talk clips are available.', topics: ['How do I report a leak?', 'How can I track my complaint?', 'What does waterlogging mean?', 'How can I save water?'], complaint: 'Open complaint form', online: 'Guidance library · no live AI responses', noMaleVoice: 'No male voice for this language is installed in this browser, so nothing is spoken (female voices are never used). In Microsoft Edge, Madhur (Hindi) and Prabhat (English) are male voices; or add a male voice in Windows Settings → Time & language → Speech.', voice: 'Voice', voiceAuto: 'Auto (male only)' },
  hi: { welcome: 'नमस्ते! मैं जलसाथी हूँ। मैं नागरिक जल सेवाओं, आम बुनियादी ढाँचे की समस्याओं और जल संरक्षण के बारे में मार्गदर्शन कर सकता हूँ। मैं आपकी कैसे मदद करूँ?', title: 'जलसाथी वर्चुअल सहायक', subtitle: 'जल सेवाओं के लिए आपका मार्गदर्शक, हिंदी और अंग्रेज़ी में।', placeholder: 'शिकायत, स्थिति या संरक्षण के बारे में पूछें…', send: 'भेजें', listen: 'अपना सवाल बोलें', stop: 'सुनना बंद करें', speak: 'जवाब सुनें', mute: 'आवाज़ बंद करें', gesture: 'नॉड एनिमेशन चलाएँ', listening: 'सुन रहा हूँ…', typing: 'सवाल पूछें या नीचे कोई विषय चुनें।', modelMissing: '/models/jalrakshak_avatar.glb पर मॉडल उपलब्ध नहीं है।', modelReady: '3D अवतार लोड हो गया। Idle, Nod और Talk क्लिप उपलब्ध हैं।', topics: ['रिसाव की शिकायत कैसे करें?', 'शिकायत की स्थिति कैसे देखें?', 'जलभराव का क्या अर्थ है?', 'पानी कैसे बचाएँ?'], complaint: 'शिकायत दर्ज करें', online: 'सहायता जानकारी · लाइव AI जवाब नहीं', noMaleVoice: 'इस ब्राउज़र में इस भाषा की कोई पुरुष आवाज़ इंस्टॉल नहीं है, इसलिए कुछ बोला नहीं जाएगा (महिला आवाज़ कभी इस्तेमाल नहीं होती)। Microsoft Edge में मधुर (हिंदी) और प्रभात (अंग्रेज़ी) पुरुष आवाज़ें हैं; या Windows सेटिंग्स → समय और भाषा → भाषण में पुरुष आवाज़ जोड़ें।', voice: 'आवाज़', voiceAuto: 'स्वतः (केवल पुरुष)' },
} satisfies Record<Language, Record<string, string | string[]>>

function answer(question: string, language: Language) {
  const q = question.normalize('NFC').toLocaleLowerCase()
  if (language === 'hi') {
    // status/tracking must be checked before filing, because "शिकायत की स्थिति" contains "शिकायत"
    if (/स्थिति|ट्रैक|track|status/.test(q)) return 'शिकायत ट्रैकिंग पेज पर अपना शिकायत नंबर खोजें। वहाँ प्राप्त, समीक्षा, आवंटित, कार्य प्रगति और समाधान की स्थिति दिखाई जाती है।'
    if (/शिकायत|रिसाव|दर्ज|report|leak/.test(q)) return 'नई शिकायत के लिए “शिकायत दर्ज करें” चुनें। समस्या का प्रकार और स्थान लिखें, उपलब्ध हो तो तस्वीर जोड़ें, फिर जमा करें। जमा करने के बाद आपको ट्रैकिंग नंबर मिलेगा।'
    if (/जलभराव|पाइप|नल|ढाँचा|ढांचा|damage|infrastructure/.test(q)) return 'जलभराव, टूटी पाइपलाइन या सार्वजनिक नल की समस्या का विवरण और सटीक स्थान साझा करें। प्रशासन समीक्षा करके फील्ड टीम को भेज सकता है।'
    if (/बचा|बचत|सहेज|संरक्षण|save|conserv/.test(q)) return 'रिसते नल ठीक करें, बाल्टी से पानी इस्तेमाल करें, वर्षा जल संचयन करें और पौधों को सुबह या शाम पानी दें।'
    if (/डैशबोर्ड|dashboard/.test(q)) return 'डैशबोर्ड पर आपकी शिकायतें, उनकी स्थिति और हाल के अपडेट दिखते हैं। मानचित्र पर क्षेत्र के रिपोर्ट किए गए मामले और परिसंपत्तियाँ देखी जा सकती हैं।'
    if (/गुणवत्ता|पीने|contamin|quality/.test(q)) return 'पानी की गुणवत्ता तस्वीर से तय नहीं की जा सकती। संदिग्ध गुणवत्ता की शिकायत दर्ज करें; पुष्टि के लिए प्रयोगशाला जाँच आवश्यक है।'
    return 'मैं शिकायत दर्ज करने, उसकी स्थिति देखने, सामान्य जल अवसंरचना समस्याएँ समझने और जल संरक्षण के बारे में मदद कर सकता हूँ। कृपया इनमें से कोई विषय पूछें।'
  }
  // status/tracking first, because "track my complaint" contains "complaint"
  if (/track|status|dashboard/.test(q)) return 'Open Complaint tracking and search for your complaint reference. The portal shows submitted, review, assignment, in-progress, and resolved updates. Your dashboard summarizes your own reports.'
  if (/report|register|leak|complaint|submit/.test(q)) return 'Choose “Open complaint form”, select the issue type, enter a clear location or landmark, describe what you observed, and attach a photo if available. Submit the form and keep the tracking number.'
  if (/waterlog|pipeline|tap|damage|infrastructure/.test(q)) return 'Waterlogging means water is collecting where it should drain away. For a damaged pipeline or broken public tap, report the exact location and visible symptoms so the local team can inspect it.'
  if (/conserv|save|reduce|rain/.test(q)) return 'Repair leaking taps, use a bucket where practical, collect rainwater, reuse suitable greywater for plants, and water gardens in the cooler morning or evening hours.'
  if (/quality|contamin|safe to drink/.test(q)) return 'A photograph cannot confirm water contamination or whether water is safe to drink. Report the concern and rely on a verified laboratory test or official advisory.'
  return 'I can explain complaint registration and tracking, common water infrastructure issues, dashboard information, and conservation. Try one of the suggested questions below.'
}
// ---------------------------------------------------------------- voice choice
// Browsers do not report a voice's gender, so voices are recognised by name. ONLY voices
// recognised as male are ever listed or used. If none exists, nothing is spoken.
const MALE_VOICE = /ravi|prabhat|madhur|hemant|मधुर|हेमंत|हेमन्त|प्रभात|रवि|kabir|guy|david|mark|james|george|daniel|ryan|thomas|\b(?:rishi|alex|fred|tom|aaron|oliver|male|man)\b/i
const FEMALE_VOICE = /neerja|heera|kalpana|swara|स्वरा|नीरजा|हीरा|कल्पना|zira|hazel|susan|aria|jenny|samantha|sonia|libby|lekha|veena|tessa|karen|moira|fiona|allison|victoria|serena|\bfemale\b|woman/i

function isMaleVoice(v: SpeechSynthesisVoice) {
  return MALE_VOICE.test(v.name) && !FEMALE_VOICE.test(v.name)
}

function voiceScore(v: SpeechSynthesisVoice, language: Language) {
  const exact = language === 'hi' ? 'hi-in' : 'en-in'
  let score = 0
  if (v.lang.toLowerCase().replace('_', '-') === exact) score += 2
  if (/natural|online/i.test(v.name)) score += 1
  return score
}

// Male voices only for a language, best (Indian accent, natural) first.
function voicesFor(language: Language, voices: SpeechSynthesisVoice[]) {
  return voices.filter(v => v.lang.toLowerCase().replace('_', '-').startsWith(language) && isMaleVoice(v)).sort((a, b) => voiceScore(b, language) - voiceScore(a, language))
}

function pickVoice(language: Language, preferred: string): SpeechSynthesisVoice | null {
  const all = window.speechSynthesis.getVoices()
  const list = voicesFor(language, all)
  const picked = list.find(v => v.name === preferred) ?? list[0]
  if (picked) return picked
  // No male Hindi voice: try any installed male voice (it may read Hindi text with an accent, or not at all).
  if (language === 'hi') return all.filter(v => isMaleVoice(v)).sort((a, b) => voiceScore(b, 'en') - voiceScore(a, 'en'))[0] ?? null
  return null
}

// ------------------------------------------------------------------- lip sync
// The browser's speech engine gives no audio or phoneme data, so the mouth is driven from the
// spoken text: each character maps to a mouth shape, we move through the text at an estimated
// speed, and every word-boundary event from the voice re-aligns us and re-calibrates the speed.
type LipState = { active: boolean; text: string; index: number; cps: number; lastTime: number; lastIndex: number }
type Viseme = readonly [open: number, round: number, smile: number]

const IDLE_LIP: LipState = { active: false, text: '', index: 0, cps: 13, lastTime: 0, lastIndex: 0 }
const CLOSED: Viseme = [0, 0, 0]
const AA: Viseme = [0.85, 0, 0]
const EE: Viseme = [0.5, 0, 0.35]
const II: Viseme = [0.3, 0, 0.65]
const OO: Viseme = [0.25, 0.75, 0]
const UU: Viseme = [0, 1, 0]
const TEETH: Viseme = [0.15, 0, 0.1]
const SMALL: Viseme = [0.28, 0, 0.05]

function visemeFor(ch: string): Viseme {
  if (/[aA]|[अआाऑ]/.test(ch)) return AA
  if (/[eE]|[एऐेै]/.test(ch)) return EE
  if (/[iIyY]|[इईिी]/.test(ch)) return II
  if (/[oO]|[ओऔोौ]/.test(ch)) return OO
  if (/[uUwW]|[उऊुू]/.test(ch)) return UU
  if (/[mMbBpP]|[पफबभम]/.test(ch)) return CLOSED
  if (/[fFvV]/.test(ch)) return TEETH
  if (/[\s.,!?;:।\-–—"'“”()]|[ंँः]/.test(ch)) return CLOSED
  return SMALL
}

function setMorph(meshes: THREE.Mesh[], name: string, value: number) {
  for (const mesh of meshes) {
    const index = mesh.morphTargetDictionary?.[name]
    if (index !== undefined && mesh.morphTargetInfluences) mesh.morphTargetInfluences[index] = value
  }
}

// ------------------------------------------------------------- hand gestures
// While speaking, the arms get a gentle "explaining" motion ADDED on top of whatever the
// Idle/Talk clip is playing. Bones are found by name (Mixamo "mixamorigRightArm", Blender
// "upper_arm.R", "RightForeArm" ...). If the arms move the wrong way on your rig, flip the
// signs or swap the axes in GESTURE below; nothing else needs to change.
type ArmBones = { arm?: THREE.Bone; fore?: THREE.Bone; hand?: THREE.Bone }
const GESTURE = {
  // Angles in radians, in WORLD directions so they work whatever the bone axes of the rig are:
  // [x, y, z]. Negative x swings the limb forward toward the viewer; z swings it outward.
  armLift: [-0.3, 0, 0.18],    // upper arm: forward and out
  foreBend: [-0.7, 0, 0],      // forearm: forward and up, hands reach roughly chest height
  handTurn: [0, 0, 0.3],       // hand: open-palm turn
  speed: 1.4,                  // gesture tempo (lower = slower)
  wobble: 0.65,                // how much the arms rise and fall (0 = static pose)
}

function findArmBones(root: THREE.Object3D) {
  const found: Record<'left' | 'right', ArmBones> = { left: {}, right: {} }
  const names: string[] = []
  root.traverse(o => {
    if (!(o as THREE.Bone).isBone) return
    names.push(o.name)
    const n = o.name.toLowerCase().replace(/^mixamorig[:_]?/, '')
    const compact = n.replace(/[^a-z]/g, '')
    const side: 'left' | 'right' | null = /^left/.test(compact) || /(^|[._\- ])l$/.test(n) ? 'left' : /^right/.test(compact) || /(^|[._\- ])r$/.test(n) ? 'right' : null
    if (!side) return
    const part = compact.replace(/^(left|right)/, '').replace(/[lr]$/, (m, i, str) => (/(arm|hand)$/.test(str.slice(0, i)) ? '' : m))
    const slot = found[side]
    if (part === 'forearm' || part === 'lowerarm') slot.fore = o as THREE.Bone
    else if (part === 'hand') slot.hand = o as THREE.Bone
    else if (part === 'arm' || part === 'upperarm') slot.arm = o as THREE.Bone
  })
  return { found, names }
}

// Some bones have no keyframes in the playing clip, so the animation mixer never resets them.
// To stop the offset piling up frame after frame (which spins the arm), we remember each bone's
// un-offset pose and the pose we wrote last; if the bone still holds what we wrote, the mixer
// did not touch it, so we start again from the remembered pose.
const gestureState = new WeakMap<THREE.Bone, { base: THREE.Quaternion; last: THREE.Quaternion | null }>()
const gestureEuler = new THREE.Euler()
const gestureQuat = new THREE.Quaternion()

const gestureParentQuat = new THREE.Quaternion()

function drive(bone: THREE.Bone | undefined, offset: number[] | null) {
  if (!bone) return
  let st = gestureState.get(bone)
  if (!st) { st = { base: bone.quaternion.clone(), last: null }; gestureState.set(bone, st) }
  if (st.last && bone.quaternion.equals(st.last)) bone.quaternion.copy(st.base)
  else st.base.copy(bone.quaternion)
  if (!offset) { st.last = null; return }
  // Apply the rotation about world axes: new local = parent^-1 * delta * parent * local
  if (bone.parent) { bone.parent.updateWorldMatrix(true, false); bone.parent.getWorldQuaternion(gestureParentQuat) } else gestureParentQuat.identity()
  const delta = gestureQuat.setFromEuler(gestureEuler.set(offset[0], offset[1], offset[2]))
  bone.quaternion.premultiply(gestureParentQuat).premultiply(delta).premultiply(gestureParentQuat.invert())
  st.last = (st.last ?? new THREE.Quaternion()).copy(bone.quaternion)
}

function applyGesture(bones: ArmBones, side: 1 | -1, strength: number, t: number, phase: number) {
  const on = strength >= 0.002
  const wave = Math.sin(t * GESTURE.speed + phase)
  const scale = (base: number[], k: number) => on ? [base[0] * k, base[1] * k * side, base[2] * k * side] : null
  // simple "explaining" motion: the forearm slowly rises and falls a little, nothing else wobbles
  const beat = Math.sin(t * GESTURE.speed * 0.5 + phase + 1.3) // slower second rhythm so it does not look mechanical
  drive(bones.arm, scale(GESTURE.armLift, strength * (1 - GESTURE.wobble / 3 + (GESTURE.wobble / 3) * beat)))
  drive(bones.fore, scale(GESTURE.foreBend, strength * (1 - GESTURE.wobble / 2 + (GESTURE.wobble / 2) * wave)))
  drive(bones.hand, scale(GESTURE.handTurn, strength * (0.6 + 0.4 * wave)))
}

function WaterScene() { const group = useRef<THREE.Group>(null); useFrame(({ clock }) => { if (group.current) { group.current.position.y = Math.sin(clock.elapsedTime * 1.3) * .08; group.current.rotation.y = Math.sin(clock.elapsedTime * .35) * .16 } }); return <group ref={group}><mesh><sphereGeometry args={[.72,48,48]}/><meshPhysicalMaterial color="#4cc7c4" roughness={.17} metalness={.16} transmission={.38} thickness={.9} clearcoat={1}/></mesh><mesh rotation={[Math.PI/2.8,.1,0]}><torusGeometry args={[1.04,.015,12,120]}/><meshStandardMaterial color="#a1ece0" emissive="#1b817d" emissiveIntensity={.35}/></mesh><mesh rotation={[.25,0,.6]}><torusGeometry args={[1.23,.008,8,120]}/><meshBasicMaterial color="#bcebe7" transparent opacity={.45}/></mesh><pointLight position={[1,2,2]} intensity={18} color="#c1fff4"/><pointLight position={[-2,-1,-2]} intensity={9} color="#26a5ae"/></group> }

type AvatarMode = 'idle' | 'nod' | 'talk'
const ACKNOWLEDGEMENT_DURATION_MS = 1350
const SPEAK_DELAY_MS = 450 // short nod, then speak (was the full nod length, which delayed the voice)

function AvatarModel({ src, mode, nodVersion, lipRef, onMissingClips, onActiveClip }: {
  src: string
  mode: AvatarMode
  nodVersion: number
  lipRef: { current: LipState }
  onMissingClips: (clips: string[]) => void
  onActiveClip: (clip: string | null) => void
}) {
  const gltf = useGLTF(src)
  const { actions, names } = useAnimations(gltf.animations, gltf.scene)
  const idleName = names.find(name => /idle/i.test(name))
  const nodName = names.find(name => /nod/i.test(name))
  const talkName = names.find(name => /talk/i.test(name))
  const currentAction = useRef<THREE.AnimationAction | null>(null)

  // The face is split into several meshes (one per material); each carries the same shape keys.
  const faceMeshes = useMemo(() => {
    const list: THREE.Mesh[] = []
    gltf.scene.traverse(object => {
      const mesh = object as THREE.Mesh
      if (mesh.isMesh && mesh.morphTargetDictionary && mesh.morphTargetInfluences) list.push(mesh)
    })
    return list
  }, [gltf.scene])
  const arms = useMemo(() => findArmBones(gltf.scene), [gltf.scene])
  const mouth = useRef({ open: 0, round: 0, smile: 0 })
  const blink = useRef({ next: 2.5, t: -1 })
  const gestureStrength = useRef(0)

  useEffect(() => {
    const { found, names: boneNames } = arms
    const count = [found.left, found.right].reduce((n, s) => n + (s.arm ? 1 : 0) + (s.fore ? 1 : 0) + (s.hand ? 1 : 0), 0)
    if (count < 6) console.warn(`[JalSaathi] Arm bones matched: ${count}/6. All bones in the model:`, boneNames.join(', '))
    else console.info('[JalSaathi] Arm bones found for hand gestures.')
  }, [arms])

  useEffect(() => {
    const required = ['Idle', 'Nod', 'Talk']
    const missing = required.filter(clip => !names.some(name => name.toLowerCase() === clip.toLowerCase()))
    onMissingClips(missing)
    if (missing.length) console.warn(`[JalSaathi] Required animation clip(s) missing: ${missing.join(', ')}. Available clips: ${names.join(', ') || 'none'}`)
  }, [names, onMissingClips])

  useEffect(() => {
    const requestedName = mode === 'nod' ? nodName : mode === 'talk' ? talkName : idleName
    const actionName = requestedName || idleName
    const activeMode: AvatarMode = requestedName ? mode : 'idle'
    const next = actionName ? actions[actionName] : undefined
    if (!next) {
      onActiveClip(null)
      console.error(`[JalSaathi] Cannot play ${mode}: required animation clip is unavailable. Available clips: ${names.join(', ') || 'none'}`)
      return
    }

    const previous = currentAction.current
    const replayNod = activeMode === 'nod' && previous === next
    if (previous === next && !replayNod) return

    next.enabled = true
    next.setLoop(activeMode === 'nod' ? THREE.LoopOnce : THREE.LoopRepeat, activeMode === 'nod' ? 1 : Infinity)
    next.clampWhenFinished = activeMode === 'nod'
    if (previous && previous !== next && previous.isRunning()) {
      next.reset().play()
      previous.crossFadeTo(next, 0.28, false)
    } else {
      if (previous === next) next.stop()
      next.reset().fadeIn(0.28).play()
      if (previous && previous !== next) previous.fadeOut(0.28)
    }
    currentAction.current = next
    onActiveClip(actionName || null)
  }, [actions, idleName, nodName, talkName, mode, nodVersion, names, onActiveClip])

  // Face + arms, every frame. This runs after the animation mixer's own update, so the
  // gesture offsets are applied on top of the freshly animated pose and never accumulate.
  useFrame((state, delta) => {
    const t = state.clock.elapsedTime
    const lip = lipRef.current
    let open = 0
    let round = 0
    let smile = 0

    if (lip.active && lip.text) {
      lip.index = Math.min(lip.text.length, lip.index + lip.cps * delta)
      if (lip.index >= lip.text.length - 0.5) {
        open = 0.12 + 0.1 * Math.abs(Math.sin(t * 9)) // estimate ran ahead of the audio: keep a gentle flutter
      } else {
        const v = visemeFor(lip.text[Math.floor(lip.index)])
        open = v[0]
        round = v[1]
        smile = v[2]
      }
    }

    const m = mouth.current
    m.open = THREE.MathUtils.damp(m.open, open, 18, delta)
    m.round = THREE.MathUtils.damp(m.round, round, 18, delta)
    m.smile = THREE.MathUtils.damp(m.smile, smile, 14, delta)
    const restingSmile = 0.25 * (1 - Math.min(1, m.open + m.round))

    const b = blink.current
    let blinkValue = 0
    if (b.t < 0 && t > b.next) b.t = 0
    if (b.t >= 0) {
      b.t += delta
      const p = b.t / 0.18
      blinkValue = p < 1 ? Math.sin(p * Math.PI) : 0
      if (p >= 1) { b.t = -1; b.next = t + 2.5 + Math.random() * 3 }
    }

    setMorph(faceMeshes, 'mouth_open', m.open)
    setMorph(faceMeshes, 'mouth_o', m.round)
    setMorph(faceMeshes, 'smile', Math.max(m.smile, restingSmile))
    setMorph(faceMeshes, 'blink', blinkValue)

    // explaining gestures: ease in while speaking, ease back to rest afterwards
    gestureStrength.current = THREE.MathUtils.damp(gestureStrength.current, lip.active ? 1 : 0, 4, delta)
    const g = gestureStrength.current
    applyGesture(arms.found.right, 1, g, t, 0)
    applyGesture(arms.found.left, -1, g * 0.85, t, 2.4)
  })

  return <primitive object={gltf.scene} position={[0, 0, 0]} scale={1} />
}

class ModelErrorBoundary extends Component<{ children: ReactNode; fallback: ReactNode; onError: () => void }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidCatch(error: Error, info: ErrorInfo) { console.warn('JalSaathi model failed to load', error.message, info.componentStack); this.props.onError() }
  render() { return this.state.failed ? this.props.fallback : this.props.children }
}

// Placeholder shown when the model is missing, placed where the avatar's head and chest would be.
const Placeholder = () => <group position={[0, 1.27, 0]} scale={0.5}><WaterScene/></group>

export function JalSaathiAssistant() {
  const [language, setLanguage] = useState<Language>('en')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [modelAvailable, setModelAvailable] = useState(false)
  const [modelFailed, setModelFailed] = useState(false)
  const [missingClips, setMissingClips] = useState<string[]>([])
  const [activeClip, setActiveClip] = useState<string | null>(null)
  const [listening, setListening] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [nodding, setNodding] = useState(false)
  const [nodVersion, setNodVersion] = useState(0)
  const [voiceNote, setVoiceNote] = useState('')
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])
  const [preferredVoice, setPreferredVoice] = useState<Record<Language, string>>(() => {
    try { return { en: localStorage.getItem('jalsaathi-voice-en') ?? '', hi: localStorage.getItem('jalsaathi-voice-hi') ?? '' } } catch { return { en: '', hi: '' } }
  })
  const acknowledgementTimer = useRef<number | null>(null)
  const recognition = useRef<SpeechRecognitionLike | null>(null)
  const lip = useRef<LipState>({ ...IDLE_LIP })
  const t = copy[language]
  const modelPath = '/models/jalrakshak_avatar.glb'
  const topics = t.topics as string[]
  const modelMessage = modelFailed ? t.modelMissing as string : missingClips.length ? `${t.modelReady} Missing: ${missingClips.join(', ')}.` : t.modelReady as string
  const mode: AvatarMode = speaking ? 'talk' : nodding ? 'nod' : 'idle'
  const languageVoices = useMemo(() => voicesFor(language, voices), [language, voices])
  const selectedVoice = languageVoices.some(v => v.name === preferredVoice[language]) ? preferredVoice[language] : ''
  const history = useMemo(() => messages.length ? messages : [{ role: 'assistant' as const, text: t.welcome as string }], [messages, t.welcome])

  useEffect(() => { let alive = true; fetch(modelPath, { method: 'HEAD' }).then(response => { const available = response.ok && !response.headers.get('content-type')?.includes('text/html'); if (alive) { setModelAvailable(available); setModelFailed(!available) } }).catch(() => { if (alive) setModelFailed(true) }); return () => { alive = false } }, [])
  useEffect(() => { setMessages([]); window.speechSynthesis?.cancel(); setSpeaking(false); setNodding(false); setVoiceNote('') }, [language])
  useEffect(() => () => { recognition.current?.stop(); window.speechSynthesis?.cancel(); if (acknowledgementTimer.current !== null) window.clearTimeout(acknowledgementTimer.current) }, [])
  // Whatever stops the speech (cancel button, language change, end of speech), the mouth must stop too.
  useEffect(() => { if (!speaking) lip.current.active = false }, [speaking])
  // Some browsers load their voice list late; ask for it early so it is ready on the first click.
  useEffect(() => {
    if (!('speechSynthesis' in window)) return
    const synth = window.speechSynthesis
    const warm = () => { setVoices(synth.getVoices()) }
    warm()
    synth.addEventListener('voiceschanged', warm)
    return () => synth.removeEventListener('voiceschanged', warm)
  }, [])
  // Tell the person up front when this language has no male voice.
  useEffect(() => {
    if (voices.length === 0) return
    setVoiceNote(languageVoices.length === 0 ? t.noMaleVoice as string : '')
  }, [voices, languageVoices, t.noMaleVoice])

  const speak = (text: string) => {
    if (!('speechSynthesis' in window)) return
    if (acknowledgementTimer.current !== null) window.clearTimeout(acknowledgementTimer.current)
    acknowledgementTimer.current = null
    setNodding(false)
    window.speechSynthesis.cancel()

    const voice = pickVoice(language, preferredVoice[language])
    if (!voice) {
      // Never fall back to a female voice: stay silent and explain why.
      console.warn('[JalSaathi] No male voice for', language, '- not speaking.')
      setVoiceNote(t.noMaleVoice as string)
      setSpeaking(false)
      return
    }
    setVoiceNote('')
    console.info('[JalSaathi] speaking with voice:', `${voice.name} (${voice.lang})`)
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = language === 'hi' && !voice.lang.toLowerCase().startsWith('hi') ? 'hi-IN' : voice.lang
    utterance.voice = voice
    utterance.pitch = 1
    utterance.rate = 1

    const startCps = language === 'hi' ? 11 : 14
    utterance.onstart = () => {
      lip.current = { active: true, text, index: 0, cps: startCps, lastTime: performance.now(), lastIndex: 0 }
      setSpeaking(true)
    }
    utterance.onboundary = event => {
      if (event.name && event.name !== 'word') return
      const l = lip.current
      if (!l.active) return
      const now = performance.now()
      const seconds = (now - l.lastTime) / 1000
      const chars = event.charIndex - l.lastIndex
      if (seconds > 0.05 && chars > 0) l.cps = Math.min(26, Math.max(6, l.cps * 0.7 + (chars / seconds) * 0.3))
      l.index = event.charIndex
      l.lastIndex = event.charIndex
      l.lastTime = now
    }
    utterance.onend = () => { lip.current.active = false; setSpeaking(false) }
    utterance.onerror = () => { lip.current.active = false; setSpeaking(false) }
    setSpeaking(true)
    try { window.speechSynthesis.speak(utterance) } catch { setSpeaking(false) }
  }
  const chooseVoice = (name: string) => {
    setPreferredVoice(prev => ({ ...prev, [language]: name }))
    try { if (name) localStorage.setItem(`jalsaathi-voice-${language}`, name); else localStorage.removeItem(`jalsaathi-voice-${language}`) } catch { /* storage unavailable */ }
  }
  const send = (text = input) => {
    const question = text.trim()
    if (!question) return
    const reply = answer(question, language)
    setMessages(rows => [...rows, { role: 'citizen', text: question }, { role: 'assistant', text: reply }])
    setInput('')
    window.speechSynthesis?.cancel()
    setSpeaking(false)
    if (acknowledgementTimer.current !== null) window.clearTimeout(acknowledgementTimer.current)
    setNodding(true)
    setNodVersion(version => version + 1)
    acknowledgementTimer.current = window.setTimeout(() => {
      acknowledgementTimer.current = null
      setNodding(false)
      speak(reply)
    }, SPEAK_DELAY_MS)
  }
  const listen = () => {
    if (listening) { recognition.current?.stop(); setListening(false); return }
    const SpeechRecognition = (window as SpeechWindow).SpeechRecognition || (window as SpeechWindow).webkitSpeechRecognition
    if (!SpeechRecognition) { setMessages(rows => [...rows, { role: 'assistant', text: language === 'hi' ? 'इस ब्राउज़र में वाक् पहचान उपलब्ध नहीं है। कृपया अपना सवाल लिखें।' : 'Speech recognition is not available in this browser. Please type your question.' }]); return }
    const instance = new SpeechRecognition()
    instance.lang = language === 'hi' ? 'hi-IN' : 'en-IN'; instance.continuous = false; instance.interimResults = false
    instance.onresult = event => { const text = event.results[0]?.[0]?.transcript; if (text) send(text) }
    instance.onerror = () => setListening(false); instance.onend = () => setListening(false)
    recognition.current = instance; setListening(true); instance.start()
  }
  const playNod = () => {
    if (acknowledgementTimer.current !== null) window.clearTimeout(acknowledgementTimer.current)
    acknowledgementTimer.current = null
    setNodding(true)
    setNodVersion(version => version + 1)
    acknowledgementTimer.current = window.setTimeout(() => { acknowledgementTimer.current = null; setNodding(false) }, ACKNOWLEDGEMENT_DURATION_MS)
  }

  return <div className="page-stack jalsaathi-page">
    {/* Side-by-side layout: avatar on the left, chat on the right (stacks on narrow screens). */}
    <style>{`
      .jalsaathi-layout { grid-template-columns: minmax(0, 1fr) !important; }
      .jalsaathi-split { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr); gap: 16px; align-items: start; }
      .jalsaathi-left, .jalsaathi-right { min-width: 0; display: flex; flex-direction: column; gap: 12px; }
      .jalsaathi-left .jalsaathi-canvas { height: 520px !important; }
      .jalsaathi-right .jalsaathi-thread { max-height: 340px; overflow-y: auto; }
      .jalsaathi-right .jalsaathi-actions { flex-wrap: wrap; }
      @media (max-width: 900px) {
        .jalsaathi-split { grid-template-columns: minmax(0, 1fr); }
        .jalsaathi-left .jalsaathi-canvas { height: 380px !important; }
      }
    `}</style>
    <header className="jalsaathi-heading"><div><span className="jalsaathi-eyebrow"><Sparkles size={13}/> JALRAKSHAK CITIZEN SERVICES</span><h1>{t.title}</h1><p>{t.subtitle}</p></div><div className="jalsaathi-language" role="group" aria-label="Assistant language"><button className={language === 'en' ? 'active' : ''} onClick={() => setLanguage('en')}>English</button><button className={language === 'hi' ? 'active' : ''} onClick={() => setLanguage('hi')}>हिन्दी</button></div></header>
    <div className="jalsaathi-layout">
      <section className="jalsaathi-chat panel" aria-label="Conversational assistant">
        <div className="jalsaathi-chat-head"><span className="jalsaathi-bot-icon"><Bot size={20}/></span><div><strong>JalSaathi</strong><small><i/> {t.online as string}</small></div><span className="jalsaathi-mode">{speaking ? 'Speaking' : nodding ? 'Acknowledging' : listening ? t.listening as string : 'Ready'}</span></div>
        <div className="jalsaathi-split"><div className="jalsaathi-left"><div className="jalsaathi-model-wrap"><div className="jalsaathi-canvas" data-animation-mode={mode} data-animation-clip={modelAvailable ? activeClip || '' : ''}>
          <Canvas camera={{ position: [0, 1.36, 1.9], fov: 30 }} dpr={[1, 1.7]}>
            <color attach="background" args={['#092c3c']}/>
            <fog attach="fog" args={['#092c3c', 4.5, 9]}/>
            {/* Three-point lighting gives the avatar depth: key, cool fill and a rim light from behind. */}
            <hemisphereLight args={['#dff7ff', '#0b2f3f', 0.9]}/>
            <directionalLight position={[2.2, 3, 3]} intensity={2.3}/>
            <directionalLight position={[-3, 1.6, 2]} intensity={0.9} color="#8fd8ff"/>
            <directionalLight position={[0, 2.5, -3]} intensity={1.8} color="#7fe8e0"/>
            {/* soft glow disc behind the avatar */}
            <mesh position={[0, 1.3, -0.7]}><circleGeometry args={[0.85, 64]}/><meshBasicMaterial color="#17667a" transparent opacity={0.5}/></mesh>
            <ModelErrorBoundary fallback={<Placeholder/>} onError={() => { setModelAvailable(false); setModelFailed(true) }}>{modelAvailable ? <Suspense fallback={<Placeholder/>}><AvatarModel src={modelPath} mode={mode} nodVersion={nodVersion} lipRef={lip} onMissingClips={setMissingClips} onActiveClip={setActiveClip}/></Suspense> : <Placeholder/>}</ModelErrorBoundary>
            {/* waist-up view: aimed at chest height, limited orbit so the back of the avatar is never shown */}
            <OrbitControls target={[0, 1.27, 0]} enablePan={false} enableZoom={false} enableDamping minPolarAngle={Math.PI * 0.4} maxPolarAngle={Math.PI * 0.56} minAzimuthAngle={-0.8} maxAzimuthAngle={0.8}/>
          </Canvas>
          <div className="jalsaathi-canvas-caption"><span className="jalsaathi-orb"><Waves size={15}/></span><span><strong>JalSaathi</strong><small>{modelAvailable ? '3D avatar' : '3D stage ready for your avatar'}</small></span><span className={`jalsaathi-speaking-indicator ${speaking ? 'active' : ''}`}><i/><i/><i/><i/></span></div></div>
          <div className="jalsaathi-model-status"><span className={modelAvailable ? 'ready' : 'placeholder'}>{modelAvailable ? '3D MODEL' : 'MODEL PLACEHOLDER'}</span><span>{modelMessage}</span>{voiceNote && <span>{voiceNote}</span>}</div></div>
        </div><div className="jalsaathi-right"><div className="jalsaathi-thread" aria-live="polite">{history.map((message, i) => <article className={`jalsaathi-message ${message.role}`} key={`${i}-${message.text}`}><span className="jalsaathi-message-icon">{message.role === 'assistant' ? <Bot size={14}/> : 'You'}</span><div>{message.text}{message.role === 'assistant' && <button className="jalsaathi-read" title={t.speak as string} onClick={() => speak(message.text)}><Volume2 size={13}/></button>}</div></article>)}</div>
        <div className="jalsaathi-topics"><span>{t.typing as string}</span>{topics.map(topic => <button key={topic} onClick={() => send(topic)}>{topic}</button>)}</div>
        <form className="jalsaathi-input" onSubmit={event => { event.preventDefault(); send() }}><button type="button" aria-label={listening ? t.stop as string : t.listen as string} className={listening ? 'listening' : ''} onClick={listen}>{listening ? <MicOff size={17}/> : <Mic size={17}/>}</button><input value={input} onChange={event => setInput(event.target.value)} placeholder={t.placeholder as string}/><button type="submit" className="send" aria-label={t.send as string}><Send size={16}/></button></form>
        <div className="jalsaathi-actions"><Link to="/app/complaints/new">{t.complaint as string}</Link><button onClick={() => speaking ? (window.speechSynthesis.cancel(), setSpeaking(false)) : speak(history.at(-1)!.text)}>{speaking ? <VolumeX size={14}/> : <Volume2 size={14}/>} {speaking ? t.mute as string : t.speak as string}</button><button onClick={playNod} disabled={!modelAvailable}><Activity size={14}/>{t.gesture as string}</button>{languageVoices.length > 0 && <label className="jalsaathi-voice" style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12 }}><span>{t.voice as string}</span><select value={selectedVoice} onChange={event => chooseVoice(event.target.value)} style={{ maxWidth: 230, font: 'inherit', padding: '5px 8px', borderRadius: 8, border: '1px solid #d8e0e6' }}><option value="">{t.voiceAuto as string}</option>{languageVoices.map(v => <option key={v.name} value={v.name}>{v.name}</option>)}</select></label>}</div></div></div>
      </section>
      <aside className="jalsaathi-info"><div className="jalsaathi-info-card"><span><Bot size={18}/></span><h2>Citizen service guide</h2><p>Get practical guidance for filing and tracking reports, understanding common water infrastructure issues, and conserving water.</p></div><div className="jalsaathi-info-card"><strong>DESIGNED FOR YOUR MODEL</strong><p>{modelMessage}</p><ul><li>Idle plays while waiting</li><li>Nod acknowledges a request</li><li>Talk plays during speech synthesis</li><li>Lips follow the spoken text (approximate sync)</li><li>Arms and hands gesture while explaining</li></ul></div><div className="jalsaathi-note"><Sparkles size={15}/><p>Answers come from a curated bilingual help guide. The assistant does not claim to use a live AI service or provide verified water quality diagnoses.</p></div></aside>
    </div>
  </div>
}