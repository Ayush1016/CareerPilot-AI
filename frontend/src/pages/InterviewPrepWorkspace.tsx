import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Loader2,
  MessageSquareCode,
  Send,
  Sparkles,
} from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner } from '../components/ErrorBanner';
import { ResumePicker } from '../components/ResumePicker';
import type { InterviewQuestion, InterviewSession, ResumeSummary } from '../types';

interface InterviewPrepWorkspaceProps {
  resumes: ResumeSummary[];
  onResumesChanged: () => Promise<void>;
  onOpenConfig: () => void;
}

export const InterviewPrepWorkspace: React.FC<InterviewPrepWorkspaceProps> = ({
  resumes,
  onResumesChanged,
  onOpenConfig,
}) => {
  const [resumeMode, setResumeMode] = useState<'existing' | 'upload'>(
    resumes.length > 0 ? 'existing' : 'upload'
  );
  const [selectedResumeId, setSelectedResumeId] = useState<number | ''>(resumes[0]?.id ?? '');
  const [resumeFile, setResumeFile] = useState<File | null>(null);

  const [targetRole, setTargetRole] = useState('');
  const [companyName, setCompanyName] = useState('');
  const [jobDescription, setJobDescription] = useState('');
  const [categoryFocus, setCategoryFocus] = useState<'mixed' | 'technical' | 'hr'>('mixed');
  const [questionCount, setQuestionCount] = useState(5);

  const [generating, setGenerating] = useState(false);
  const [sessions, setSessions] = useState<InterviewSession[]>([]);
  const [activeSession, setActiveSession] = useState<InterviewSession | null>(null);
  const [activeQuestionIdx, setActiveQuestionIdx] = useState(0);
  const [answerDraft, setAnswerDraft] = useState('');
  const [evaluating, setEvaluating] = useState(false);
  const [showSuggested, setShowSuggested] = useState(false);
  const [error, setError] = useState<Error | string | null>(null);

  useEffect(() => {
    if (resumes.length > 0 && selectedResumeId === '') {
      setSelectedResumeId(resumes[0].id);
      setResumeMode('existing');
    }
  }, [resumes, selectedResumeId]);

  const loadSessions = async () => {
    try {
      const list = await api.listInterviewSessions();
      setSessions(list);
      if (list.length > 0 && !activeSession) {
        setActiveSession(list[0]);
        setAnswerDraft(list[0].questions[0]?.user_answer || '');
      }
    } catch (err) {
      setError(err as Error);
    }
  };

  useEffect(() => {
    void loadSessions();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const currentQuestion: InterviewQuestion | undefined =
    activeSession?.questions[activeQuestionIdx];

  const handleSelectQuestion = (idx: number, session: InterviewSession = activeSession!) => {
    setActiveQuestionIdx(idx);
    setAnswerDraft(session.questions[idx]?.user_answer || '');
    setShowSuggested(false);
  };

  const handleGenerateSession = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!targetRole.trim()) {
      setError('Please enter a target role title.');
      return;
    }
    if (jobDescription.trim().length < 25) {
      setError('Please paste a job description (at least 25 characters).');
      return;
    }
    if (resumeMode === 'existing' && !selectedResumeId) {
      setError('Please select a saved resume or upload a new file.');
      return;
    }
    if (resumeMode === 'upload' && !resumeFile) {
      setError('Please choose a PDF or DOCX resume file.');
      return;
    }

    setGenerating(true);
    try {
      const created = await api.createInterviewSession({
        targetRole: targetRole.trim(),
        companyName: companyName.trim() || undefined,
        jobDescription: jobDescription.trim(),
        categoryFocus,
        questionCount,
        resumeId: resumeMode === 'existing' ? Number(selectedResumeId) : undefined,
        resumeFile: resumeMode === 'upload' && resumeFile ? resumeFile : undefined,
      });
      if (resumeMode === 'upload') {
        await onResumesChanged();
        setResumeFile(null);
      }
      const updated = await api.listInterviewSessions();
      setSessions(updated);
      setActiveSession(created);
      handleSelectQuestion(0, created);
    } catch (err) {
      if (resumeMode === 'upload') await onResumesChanged();
      setError(err as Error);
    } finally {
      setGenerating(false);
    }
  };

  const handleSubmitAnswer = async () => {
    if (!currentQuestion || !activeSession) return;
    if (answerDraft.trim().length < 10) {
      setError('Please write a complete answer (at least 10 characters) before submitting.');
      return;
    }

    setEvaluating(true);
    setError(null);
    try {
      await api.submitInterviewAnswer(currentQuestion.id, answerDraft.trim());
      const refreshed = await api.getInterviewSession(activeSession.id);
      setActiveSession(refreshed);
      const updatedSessions = await api.listInterviewSessions();
      setSessions(updatedSessions);
    } catch (err) {
      setError(err as Error);
    } finally {
      setEvaluating(false);
    }
  };

  return (
    <div>
      <ErrorBanner error={error} onDismiss={() => setError(null)} onOpenConfig={onOpenConfig} />

      <div className="split-workspace">
        {/* Left: Generator & Sessions */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <form className="card" onSubmit={handleGenerateSession}>
            <div className="card-header">
              <div>
                <h3 className="card-title">Generate Interview Loop</h3>
                <p className="card-description">
                  Tailored Technical &amp; HR questions based on your resume and JD
                </p>
              </div>
            </div>

            <ResumePicker
              resumes={resumes}
              mode={resumeMode}
              onModeChange={setResumeMode}
              selectedResumeId={selectedResumeId}
              onSelectResumeId={setSelectedResumeId}
              selectedFile={resumeFile}
              onSelectFile={setResumeFile}
            />

            <div className="grid-2" style={{ gap: 12 }}>
              <div className="form-group">
                <label className="form-label" htmlFor="int-role">
                  Target Role *
                </label>
                <input
                  id="int-role"
                  className="input"
                  type="text"
                  placeholder="e.g. Full-Stack Developer"
                  value={targetRole}
                  onChange={(e) => setTargetRole(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="int-company">
                  Company (Optional)
                </label>
                <input
                  id="int-company"
                  className="input"
                  type="text"
                  placeholder="e.g. Microsoft"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                />
              </div>
            </div>

            <div className="grid-2" style={{ gap: 12 }}>
              <div className="form-group">
                <label className="form-label" htmlFor="int-focus">
                  Question Focus
                </label>
                <select
                  id="int-focus"
                  className="select"
                  value={categoryFocus}
                  onChange={(e) =>
                    setCategoryFocus(e.target.value as 'mixed' | 'technical' | 'hr')
                  }
                >
                  <option value="mixed">Mixed (Technical + HR)</option>
                  <option value="technical">Technical Only</option>
                  <option value="hr">HR / Behavioral Only</option>
                </select>
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="int-count">
                  Number of Questions
                </label>
                <select
                  id="int-count"
                  className="select"
                  value={questionCount}
                  onChange={(e) => setQuestionCount(Number(e.target.value))}
                >
                  <option value={4}>4 Questions</option>
                  <option value={5}>5 Questions</option>
                  <option value={6}>6 Questions</option>
                  <option value={8}>8 Questions</option>
                </select>
              </div>
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="int-jd">
                Job Description *
              </label>
              <textarea
                id="int-jd"
                className="textarea"
                rows={5}
                placeholder="Paste the job requirements and tech stack..."
                value={jobDescription}
                onChange={(e) => setJobDescription(e.target.value)}
              />
            </div>

            <button type="submit" className="btn btn-primary btn-full" disabled={generating}>
              {generating ? (
                <>
                  <Loader2 size={16} className="spin" /> Generating Tailored Questions...
                </>
              ) : (
                <>
                  <Sparkles size={16} /> Start New Interview Session
                </>
              )}
            </button>
          </form>

          {sessions.length > 0 && (
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Practice Sessions ({sessions.length})</h3>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {sessions.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    className={`history-item ${activeSession?.id === s.id ? 'selected' : ''}`}
                    onClick={() => {
                      setActiveSession(s);
                      handleSelectQuestion(0, s);
                    }}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: '0.84rem' }}>
                        {s.target_role}
                        {s.company_name ? ` @ ${s.company_name}` : ''}
                      </div>
                      <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                        {s.answered_count}/{s.total_questions} practiced • {s.category_focus}
                      </div>
                    </div>
                    {s.average_score !== null && (
                      <span className="badge badge-success">{s.average_score}/100</span>
                    )}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right: Active Session Coach */}
        <div>
          {activeSession && currentQuestion ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
              {/* Session Header & Question Pills */}
              <div className="card">
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    flexWrap: 'wrap',
                    gap: 12,
                    marginBottom: 14,
                  }}
                >
                  <div>
                    <h2 style={{ fontSize: '1.2rem', fontWeight: 800 }}>
                      {activeSession.target_role}
                      {activeSession.company_name ? ` — ${activeSession.company_name}` : ''}
                    </h2>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                      {activeSession.answered_count} of {activeSession.total_questions} questions
                      evaluated
                      {activeSession.average_score !== null
                        ? ` • Session Avg: ${activeSession.average_score}/100`
                        : ''}
                    </div>
                  </div>
                  <span className="badge badge-neutral">Model: {activeSession.model_used}</span>
                </div>

                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  {activeSession.questions.map((q, idx) => (
                    <button
                      key={q.id}
                      type="button"
                      className={`btn btn-sm ${
                        idx === activeQuestionIdx ? 'btn-primary' : 'btn-secondary'
                      }`}
                      onClick={() => handleSelectQuestion(idx)}
                    >
                      Q{q.question_order}
                      {q.evaluation_score !== null && (
                        <CheckCircle2
                          size={13}
                          color={idx === activeQuestionIdx ? '#fff' : 'var(--emerald-600)'}
                        />
                      )}
                    </button>
                  ))}
                </div>
              </div>

              {/* Active Question Card */}
              <div className="card">
                <div style={{ display: 'flex', gap: 8, marginBottom: 12, flexWrap: 'wrap' }}>
                  <span
                    className={`badge ${
                      currentQuestion.category.toLowerCase().includes('tech')
                        ? 'badge-brand'
                        : 'badge-warning'
                    }`}
                  >
                    {currentQuestion.category}
                  </span>
                  <span className="badge badge-neutral">
                    Difficulty: {currentQuestion.difficulty}
                  </span>
                </div>

                <h3 style={{ fontSize: '1.12rem', fontWeight: 700, lineHeight: 1.45 }}>
                  {currentQuestion.question_text}
                </h3>

                {currentQuestion.rationale && (
                  <p
                    style={{
                      marginTop: 10,
                      padding: '10px 12px',
                      background: 'var(--bg-subtle)',
                      borderRadius: 8,
                      fontSize: '0.81rem',
                      color: 'var(--text-secondary)',
                    }}
                  >
                    <strong>Why interviewers ask this:</strong> {currentQuestion.rationale}
                  </p>
                )}

                <div className="form-group" style={{ marginTop: 18 }}>
                  <label className="form-label" htmlFor="candidate-answer">
                    Your Answer
                  </label>
                  <textarea
                    id="candidate-answer"
                    className="textarea"
                    rows={6}
                    placeholder="Write your response as you would explain it in an interview (use concrete architecture decisions for technical questions or the STAR framework for behavioral questions)..."
                    value={answerDraft}
                    onChange={(e) => setAnswerDraft(e.target.value)}
                  />
                </div>

                <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={evaluating}
                    onClick={handleSubmitAnswer}
                  >
                    {evaluating ? (
                      <>
                        <Loader2 size={16} className="spin" /> Evaluating Answer...
                      </>
                    ) : (
                      <>
                        <Send size={15} />{' '}
                        {currentQuestion.evaluation_score !== null
                          ? 'Re-submit & Evaluate'
                          : 'Submit Answer for AI Feedback'}
                      </>
                    )}
                  </button>

                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => setShowSuggested((prev) => !prev)}
                  >
                    {showSuggested ? (
                      <>
                        <ChevronUp size={15} /> Hide Suggested Answer
                      </>
                    ) : (
                      <>
                        <ChevronDown size={15} /> Show Suggested Answer
                      </>
                    )}
                  </button>
                </div>
              </div>

              {/* AI Evaluation Feedback */}
              {currentQuestion.evaluation_score !== null && (
                <div className="card">
                  <div className="card-header">
                    <div>
                      <h3 className="card-title">AI Answer Evaluation</h3>
                      <p className="card-description">Coach scorecard and refinement pointers</p>
                    </div>
                    <span
                      className={`badge ${
                        currentQuestion.evaluation_score >= 75
                          ? 'badge-success'
                          : currentQuestion.evaluation_score >= 50
                          ? 'badge-brand'
                          : 'badge-warning'
                      }`}
                      style={{ fontSize: '0.9rem', padding: '5px 12px' }}
                    >
                      Score: {currentQuestion.evaluation_score} / 100
                    </span>
                  </div>

                  <p
                    style={{
                      fontSize: '0.88rem',
                      color: 'var(--text-secondary)',
                      lineHeight: 1.6,
                      marginBottom: 16,
                    }}
                  >
                    {currentQuestion.evaluation_feedback}
                  </p>

                  <div className="grid-2">
                    <div>
                      <div
                        style={{
                          fontSize: '0.82rem',
                          fontWeight: 700,
                          color: 'var(--emerald-600)',
                          marginBottom: 8,
                        }}
                      >
                        What Worked Well
                      </div>
                      <ul className="clean-list">
                        {currentQuestion.strengths.map((s, idx) => (
                          <li key={idx}>
                            <span>•</span>
                            <span>{s}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <div>
                      <div
                        style={{
                          fontSize: '0.82rem',
                          fontWeight: 700,
                          color: 'var(--amber-600)',
                          marginBottom: 8,
                        }}
                      >
                        Areas to Strengthen
                      </div>
                      <ul className="clean-list">
                        {currentQuestion.improvements.map((imp, idx) => (
                          <li key={idx}>
                            <span>•</span>
                            <span>{imp}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              )}

              {/* Suggested Model Answer */}
              {showSuggested && (
                <div className="card">
                  <h3 className="card-title" style={{ marginBottom: 10 }}>
                    Suggested Model Answer
                  </h3>
                  <div
                    style={{
                      padding: 15,
                      background: 'var(--brand-50)',
                      border: '1px solid var(--brand-100)',
                      borderRadius: 'var(--radius-sm)',
                      fontSize: '0.88rem',
                      lineHeight: 1.65,
                      whiteSpace: 'pre-wrap',
                    }}
                  >
                    {currentQuestion.suggested_answer}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="empty-state">
              <div className="empty-icon">
                <MessageSquareCode size={24} />
              </div>
              <h3 style={{ fontSize: '1.05rem', fontWeight: 700, marginBottom: 6 }}>
                Rehearse Technical &amp; Behavioral Interviews
              </h3>
              <p
                style={{
                  fontSize: '0.87rem',
                  color: 'var(--text-muted)',
                  maxWidth: 460,
                  margin: '0 auto',
                }}
              >
                Select your resume and paste a target job description on the left to generate custom
                interview questions, submit practice responses, and receive scored feedback plus
                model answers.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
