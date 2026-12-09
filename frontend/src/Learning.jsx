import { createContext, useContext, useEffect, useState } from 'react'
import { Alert, Button, Chip, FormControlLabel, LinearProgress, Radio, RadioGroup, TextField } from '@mui/material'
import ArrowBackRounded from '@mui/icons-material/ArrowBackRounded'
import ArrowForwardRounded from '@mui/icons-material/ArrowForwardRounded'
import GraphicEqRounded from '@mui/icons-material/GraphicEqRounded'
import HeadphonesRounded from '@mui/icons-material/HeadphonesRounded'
import { Link, Outlet, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, errorMessage, publicApi } from './api'
import { dateTime } from './format'
import { PageHeading, Pending, Problem } from './ui'
import './learning.css'

const endpoint = '/api/learning'
const languageNames = { en: 'English', ta: 'தமிழ்', hi: 'हिन्दी' }
const families = {
  en: { strings: 'Strings', wind: 'Wind', percussion: 'Percussion', keyboard: 'Keyboard' },
  ta: { strings: 'தந்திக் கருவிகள்', wind: 'ஊதுகருவிகள்', percussion: 'தாளக் கருவிகள்', keyboard: 'விசைப்பலகைக் கருவிகள்' },
  hi: { strings: 'तंत्री वाद्य', wind: 'सुषिर वाद्य', percussion: 'ताल वाद्य', keyboard: 'कुंजी वाद्य' },
}
const headings = {
  en: ['About the instrument', 'Playing technique', 'Musical traditions', 'Listen', 'Educational sources'],
  ta: ['கருவியைப் பற்றி', 'வாசிக்கும் முறை', 'இசை மரபுகள்', 'கேளுங்கள்', 'கல்வி ஆதாரங்கள்'],
  hi: ['वाद्य परिचय', 'वादन विधि', 'संगीत परंपराएँ', 'सुनें', 'शैक्षिक स्रोत'],
}
const LanguageContext = createContext('en')

function withLanguage(path, language) {
  return path + '?language=' + language
}

function mediaUrl(path) {
  return publicApi.getUri({ url: path })
}

export function LearningLayout() {
  const [params, setParams] = useSearchParams()
  const language = Object.hasOwn(languageNames, params.get('language')) ? params.get('language') : 'en'
  return <LanguageContext.Provider value={language}>
    <div className="learning-toolbar">
      <nav aria-label="Learning navigation">
        <Link to={withLanguage('/learn', language)}>Instrument library</Link>
        <Link to={withLanguage('/learn/quiz', language)}>Quiz</Link>
        <Link to={withLanguage('/learn/history', language)}>Quiz history</Link>
      </nav>
      <label>Content language
        <select value={language} onChange={(event) => setParams({ language: event.target.value }, { replace: true })}>
          {Object.entries(languageNames).map(([id, name]) => <option key={id} value={id} lang={id}>{name}</option>)}
        </select>
      </label>
    </div>
    <Outlet />
  </LanguageContext.Provider>
}

function useResource(url) {
  const [state, setState] = useState({ url: null })
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setState({ url })
    api.get(url, { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) setState({ url, data })
    }).catch((error) => {
      if (!controller.signal.aborted) setState({ url, error: errorMessage(error) })
    })
    return () => controller.abort()
  }, [url, revision])
  return { ...(state.url === url ? state : {}), retry: () => setRevision((value) => value + 1) }
}

function ImageTile({ item }) {
  return <div className="instrument-image">
    {item.image ? <img src={mediaUrl(item.image.url)} alt={item.name} loading="lazy" />
      : <GraphicEqRounded aria-hidden="true" />}
  </div>
}

function MediaCredit({ credit }) {
  return <p className="media-credit">
    <a href={credit.source_url} target="_blank" rel="noreferrer">{credit.title}</a>
    {' · '}{credit.artist}{' · '}
    {credit.license_url
      ? <a href={credit.license_url} target="_blank" rel="noreferrer">{credit.license}</a> : credit.license}
    {' · '}{credit.changes}
  </p>
}

export function InstrumentLibrary() {
  const language = useContext(LanguageContext)
  const [q, setQ] = useState('')
  const [family, setFamily] = useState('')
  const query = new URLSearchParams({ language, q })
  if (family) query.set('family', family)
  const { data, error, retry } = useResource(endpoint + '/instruments?' + query)
  return <>
    <section className="learning-hero">
      <PageHeading eyebrow="Learning studio" title="Instrument library"
        description="Explore twelve instruments, how they are played, and the traditions they belong to."
        action={<Button component={Link} to={withLanguage('/learn/quiz', language)} variant="contained"
          startIcon={<HeadphonesRounded />}>Take a quiz</Button>} />
      <p className="learning-note">The library covers 12 instruments. The analysis model has direct labels for sitar, tabla, and violin.</p>
    </section>
    <div className="learning-filters">
      <TextField size="small" label="Search instruments" value={q} onChange={(event) => setQ(event.target.value)} />
      <label>Instrument family
        <select value={family} onChange={(event) => setFamily(event.target.value)}>
          <option value="">All families</option>
          {Object.entries(families[language]).map(([key, label]) => <option value={key} key={key}>{label}</option>)}
        </select>
      </label>
    </div>
    {error ? <Problem message={error} retry={retry} /> : !data ? <Pending message="Loading instruments…" />
      : data.length ? <ul className="instrument-grid" lang={language}>
        {data.map((item) => <li key={item.slug} className="panel instrument-card">
          <Link to={withLanguage('/learn/instruments/' + item.slug, language)}>
            <ImageTile item={item} />
            <div className="instrument-card-body">
              <span className="instrument-family">{families[language][item.family]}</span>
              <h2>{item.name}</h2>
              <p>{item.region}</p>
              <ArrowForwardRounded fontSize="small" aria-hidden="true" />
            </div>
          </Link>
        </li>)}
      </ul> : <div className="panel empty-state">No instruments match your search.</div>}
  </>
}

export function InstrumentLesson() {
  const language = useContext(LanguageContext)
  const { slug } = useParams()
  const { data, error, retry } = useResource(endpoint + '/instruments/' + encodeURIComponent(slug) + '?language=' + language)
  const [about, playing, traditions, listen, sources] = headings[language]
  return <>
    <Link className="back-link" to={withLanguage('/learn', language)}><ArrowBackRounded fontSize="inherit" /> Instrument library</Link>
    {error ? <Problem message={error} retry={retry} /> : !data ? <Pending message="Loading lesson…" /> : <>
      <div lang={language}>
        <PageHeading eyebrow={families[language][data.family]} title={data.name} description={data.region} />
        <div className="lesson-grid">
          <div className="panel lesson-image"><ImageTile item={data} />{data.image && <MediaCredit credit={data.image} />}</div>
          <article className="panel lesson-copy">
            <h2>{about}</h2><p>{data.description}</p>
            <h2>{playing}</h2><p>{data.technique}</p>
            <h2>{traditions}</h2><p>{data.traditions}</p>
          </article>
        </div>
        <section className="panel lesson-listen">
          <h2>{listen}</h2>
          {data.samples.length ? data.samples.map((sample) => <div key={sample.id} className="lesson-audio">
            <strong>{sample.title}</strong>
            <audio controls preload="metadata" src={mediaUrl(sample.url)} aria-label={'Audio example: ' + sample.title} />
            <MediaCredit credit={sample} />
          </div>) : <p className="muted">A verified audio example is unavailable. This instrument appears as a text question in the quiz.</p>}
        </section>
        <section className="panel lesson-sources">
          <h2>{sources}</h2>
          <ul>{data.sources.map((source) => <li key={source.url}><a target="_blank" rel="noreferrer" href={source.url}>{source.label}</a></li>)}</ul>
        </section>
      </div>
    </>}
  </>
}

export function QuizStart() {
  const language = useContext(LanguageContext)
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function start() {
    setError('')
    setBusy(true)
    try {
      const { data } = await api.post(endpoint + '/quizzes', { language })
      navigate(withLanguage('/learn/quiz/' + data.id, language), { state: { quiz: data } })
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }
  return <section className="panel quiz-start">
    <div className="quiz-icon"><HeadphonesRounded /></div>
    <PageHeading eyebrow="Listening practice" title="Recognize the instrument"
      description="Identify instruments by ear or from a written clue. Each quiz covers all twelve instruments." />
    <p className="muted">Your answers and explanations appear after submission.</p>
    <Button variant="contained" size="large" disabled={busy} onClick={start}>
      {busy ? 'Preparing quiz…' : 'Start quiz'}
    </Button>
    {error && <Problem message={error} />}
  </section>
}

function QuizAudio({ path }) {
  const [state, setState] = useState({})
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    let objectUrl
    const controller = new AbortController()
    setState({})
    api.get(path, { responseType: 'blob', signal: controller.signal }).then(({ data }) => {
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(data)
      setState({ url: objectUrl })
    }).catch(() => {
      if (!controller.signal.aborted) setState({ error: 'Could not load the audio example.' })
    })
    return () => {
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [path, revision])
  if (state.error) return <Problem message={state.error} retry={() => setRevision((value) => value + 1)} />
  return state.url ? <audio controls preload="metadata" src={state.url} aria-label="Quiz audio example" />
    : <Pending message="Loading quiz audio…" />
}

export function QuizPage() {
  const { id } = useParams()
  const { data, error, retry } = useResource(endpoint + '/quizzes/' + id)
  if (error) return <Problem message={error} retry={retry} />
  return data ? <QuizAttempt key={id} initial={data} /> : <Pending message="Loading quiz…" />
}

function QuizAttempt({ initial }) {
  const [quiz, setQuiz] = useState(initial)
  const [answers, setAnswers] = useState({})
  const [index, setIndex] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const question = quiz.questions[index]
  const answerCount = Object.keys(answers).length

  async function submit() {
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post(endpoint + '/quizzes/' + quiz.id + '/submit', { answers })
      setQuiz(data)
      window.scrollTo(0, 0)
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  if (quiz.submitted_at) return <QuizResult quiz={quiz} />
  return <>
    <PageHeading eyebrow="Instrument quiz" title={'Question ' + (index + 1) + ' of ' + quiz.total}
      description={answerCount + ' of ' + quiz.total + ' answered · ' + languageNames[quiz.language]} />
    <section className="panel quiz-card">
      <LinearProgress variant="determinate" value={answerCount / quiz.total * 100} aria-label="Quiz progress" />
      <Chip label={question.kind === 'audio' ? 'Listening question' : 'Written clue'} size="small" variant="outlined" />
      <h2 id="quiz-question" lang={quiz.language}>{question.prompt}</h2>
      {question.audio_url && <QuizAudio key={question.id} path={question.audio_url} />}
      <RadioGroup aria-labelledby="quiz-question" name={'answer-' + question.id}
        value={answers[question.id] ?? ''} lang={quiz.language} onChange={(event) =>
          setAnswers({ ...answers, [question.id]: Number(event.target.value) })}>
        {question.options.map((label, value) => <FormControlLabel key={value} value={value} control={<Radio />} label={label} />)}
      </RadioGroup>
      {error && <Problem message={error} />}
      <div className="quiz-actions">
        <Button variant="outlined" disabled={!index || busy} onClick={() => setIndex(index - 1)}>Previous</Button>
        {index + 1 < quiz.total
          ? <Button variant="contained" disabled={answers[question.id] == null} onClick={() => setIndex(index + 1)}>Next question</Button>
          : <Button variant="contained" disabled={answerCount !== quiz.total || busy} onClick={submit}>
            {busy ? 'Scoring…' : 'Submit answers'}
          </Button>}
      </div>
    </section>
  </>
}

function QuizResult({ quiz }) {
  return <>
    <section className="panel quiz-score">
      <div><span className="eyebrow">Quiz complete</span><h1>{quiz.score} / {quiz.total}</h1><p>Correct answers · {languageNames[quiz.language]}</p></div>
      <Button component={Link} to={withLanguage('/learn/history', quiz.language)} variant="outlined">Quiz history</Button>
    </section>
    <ol className="quiz-review">
      {quiz.questions.map((question) => <li className="panel" key={question.id} lang={quiz.language}>
        <h2>{question.prompt}</h2>
        <p className={question.correct === question.selected ? 'correct-answer' : 'missed-answer'}>
          Your answer: {question.options[question.selected]}
        </p>
        <p><strong>Correct answer:</strong> {question.options[question.correct]}</p>
        <p className="muted">{question.explanation}</p>
        {question.audio_credit && <MediaCredit credit={question.audio_credit} />}
      </li>)}
    </ol>
  </>
}

export function QuizHistory() {
  const [offset, setOffset] = useState(0)
  const { data, error, retry } = useResource(endpoint + '/quizzes/history?limit=20&offset=' + offset)
  return <>
    <PageHeading title="Quiz history" description="Review scores or return to an unfinished quiz." />
    {error ? <Problem message={error} retry={retry} /> : !data ? <Pending message="Loading quiz history…" />
      : !data.length && !offset ? <Alert severity="info">You have no quiz attempts yet.</Alert> : <>
        <ul className="panel history-list">
          {data.map((item) => <li key={item.id}>
            <Link className="history-link" to={withLanguage('/learn/quiz/' + item.id, item.language)}>
              <span className="file-icon"><HeadphonesRounded /></span>
              <span className="history-name"><strong>Instrument quiz</strong><small>{dateTime(item.created_at)} · {languageNames[item.language]}</small></span>
              <Chip label={item.submitted_at ? item.score + ' / ' + item.total : 'In progress'} variant="outlined" />
            </Link>
          </li>)}
        </ul>
        {(offset > 0 || data.length === 20) && <div className="pagination">
          <Button disabled={!offset} onClick={() => setOffset(offset - 20)}>Previous</Button>
          <Button disabled={data.length < 20} onClick={() => setOffset(offset + 20)}>Next</Button>
        </div>}
      </>}
  </>
}
