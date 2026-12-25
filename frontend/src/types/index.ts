export type WorkspaceId =
  | 'landing'
  | 'dashboard'
  | 'job_hunter'
  | 'resume'
  | 'ats'
  | 'improver'
  | 'job_match'
  | 'interview'
  | 'applications'
  | 'assistant'
  | 'intelligence'
  | 'notifications';

export interface ConfigStatus {
  status: string;
  ai_configured: boolean;
  model: string;
  base_url: string;
  database_type: string;
  max_upload_size_mb: number;
  message: string;
}

export interface ResumeCategoryScore {
  key: string;
  label: string;
  score: number;
  weight_pct: number;
  rationale: string;
}

export interface ResumeSummary {
  id: number;
  filename: string;
  display_name: string;
  file_type: string;
  file_size_bytes: number;
  word_count: number;
  is_active: boolean;
  has_raw_file: boolean;
  analysis_status: 'analyzed' | 'not_analyzed';
  extracted_text_preview: string;
  latest_score: number | null;
  latest_analysis_id: number | null;
  candidate_name: string | null;
  headline: string | null;
  created_at: string;
}

export interface ResumeDetail extends ResumeSummary {
  extracted_text: string;
}

export interface SkillCategory {
  category: string;
  items: string[];
}

export interface EducationItem {
  institution: string;
  degree: string;
  period: string | null;
  details: string | null;
}

export interface ExperienceItem {
  role: string;
  company: string;
  period: string | null;
  highlights: string[];
}

export interface ProjectItem {
  name: string;
  technologies: string[];
  description: string;
}

export interface ResumeAnalysis {
  id: number;
  resume_id: number;
  resume_filename: string;
  candidate_name: string | null;
  headline: string | null;
  overall_score: number;
  category_scores: ResumeCategoryScore[];
  summary: string;
  skills: SkillCategory[];
  education: EducationItem[];
  experience: ExperienceItem[];
  projects: ProjectItem[];
  strengths: string[];
  weaknesses: string[];
  recommendations: string[];
  model_used: string;
  created_at: string;
}

export interface ATSAnalysis {
  id: number;
  resume_id: number;
  resume_filename: string;
  job_title: string;
  job_description_preview: string;
  ats_score: number;
  keyword_coverage_pct: number;
  matched_keywords: string[];
  missing_keywords: string[];
  missing_skills: string[];
  formatting_findings: string[];
  recommendations: string[];
  summary: string;
  model_used: string;
  created_at: string;
}

export type ImprovementSectionType = 'summary' | 'experience' | 'project';

export interface ResumeImprovement {
  id: number;
  section_type: ImprovementSectionType;
  target_role: string | null;
  original_content: string;
  improved_content: string;
  alternative_version: string | null;
  key_changes: string[];
  impact_notes: string;
  model_used: string;
  created_at: string;
}

export interface SkillGapDetail {
  skill: string;
  importance: 'Critical' | 'Important' | 'Nice-to-Have';
  status: 'Matched' | 'Partial' | 'Missing';
  guidance: string;
}

export interface JobMatch {
  id: number;
  resume_id: number;
  resume_filename: string;
  role_title: string;
  company_name: string | null;
  compatibility_score: number;
  technical_fit_score: number;
  experience_fit_score: number;
  education_fit_score: number;
  verdict: string;
  summary: string;
  matching_skills: string[];
  missing_skills: string[];
  skill_gap_details: SkillGapDetail[];
  recommendations: string[];
  model_used: string;
  created_at: string;
}

export interface InterviewQuestion {
  id: number;
  question_order: number;
  category: string;
  difficulty: string;
  question_text: string;
  rationale: string;
  suggested_answer: string;
  user_answer: string | null;
  evaluation_score: number | null;
  evaluation_feedback: string | null;
  strengths: string[];
  improvements: string[];
  answered_at: string | null;
}

export interface InterviewSession {
  id: number;
  resume_id: number | null;
  target_role: string;
  company_name: string | null;
  category_focus: string;
  total_questions: number;
  answered_count: number;
  average_score: number | null;
  model_used: string;
  created_at: string;
  questions: InterviewQuestion[];
}

// ---- Smart Application Tracker ----
export type ApplicationStatus =
  | 'Discovered'
  | 'Shortlisted'
  | 'Ready to Apply'
  | 'Applied'
  | 'Assessment'
  | 'Interview'
  | 'Rejected'
  | 'Offer Received';

export interface JobApplication {
  id: number;
  company_name: string;
  role_title: string;
  status: ApplicationStatus;
  platform: string | null;
  location: string | null;
  job_url: string | null;
  salary_range: string | null;
  applied_date: string | null;
  follow_up_date: string | null;
  interview_status: string | null;
  match_score: number | null;
  resume_id: number | null;
  tailored_resume_id: number | null;
  resume_version_used: string | null;
  discovered_job_id: number | null;
  submission_mode: string | null;
  confirmation_id: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface SmartTrackerAnalytics {
  total_tracked: number;
  by_status: Record<string, number>;
  by_platform: Record<string, number>;
  by_interview_status: Record<string, number>;
  avg_match_score: number | null;
  applied_or_beyond_count: number;
  interview_or_offer_count: number;
  offers_count: number;
  upcoming_follow_ups_count: number;
}

// ---- Autonomous AI Job Hunter ----
export interface JobSourceStatus {
  id: string;
  name: string;
  category: 'Public Live Feed' | 'Authorized Partner API' | 'Public ATS Feed' | 'Manual Import';
  connected: boolean;
  supports_auto_apply: boolean;
  required_credentials: string[];
  status_message: string;
}

export interface EmploymentRecord {
  id?: string;
  company: string;
  designation: string;
  employment_type:
    | 'Full-time'
    | 'Internship'
    | 'Trainee / Apprenticeship'
    | 'Freelance'
    | 'Part-time'
    | 'Contract';
  start_date: string | null;
  end_date: string | null;
  start_label?: string | null;
  end_label?: string | null;
  is_current: boolean;
  duration_months?: number;
  duration_label?: string;
  dates_verified?: boolean;
  highlights?: string[];
}

export interface ResumeProfile {
  resume_id: number;
  resume_filename: string;
  candidate_name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  years_of_experience: number;
  full_time_months: number;
  internship_months: number;
  total_verified_months: number;
  overlap_months_deducted: number;
  verification_status: string;
  confidence_label: string;
  experience_display: string;
  user_edited_experience: boolean;
  employment_records: EmploymentRecord[];
  calculation_details: string[];
  seniority_level: string;
  education_level: string;
  technical_skills: string[];
  inferred_titles: string[];
  updated_at: string;
}

export interface WeightBreakdownItem {
  dimension: string;
  raw_score_pct: number;
  weight: number;
  weighted_points: number;
  explanation: string;
}

export interface RelevantProjectMatch {
  name: string;
  matched_technologies: string[];
  relevance_note: string;
}

export interface ExistingKeywordItem {
  keyword: string;
  evidence: string;
}

export interface MissingKeywordIntelItem {
  keyword: string;
  requirement_level: 'Mandatory' | 'Preferred';
  why_it_matters: string;
  suggested_resume_section: string;
  demonstrating_project_or_experience: string;
}

export interface RecommendedKeywordItem {
  keyword: string;
  reason: string;
  supporting_evidence: string;
}

export interface JobEvaluation {
  id: number;
  resume_id: number;
  job_id: number;
  overall_match_pct: number;
  skills_match_pct: number;
  experience_compatibility_pct: number;
  education_compatibility_pct: number;
  responsibilities_match_pct: number;
  keyword_coverage_pct: number;
  weight_breakdown: WeightBreakdownItem[];
  matching_skills: string[];
  missing_mandatory_skills: string[];
  missing_preferred_skills: string[];
  experience_comparison: string;
  location_compatibility: string;
  salary_compatibility: string;
  score_reasons: string[];
  responsibilities_comparison: string;
  relevant_projects: RelevantProjectMatch[];
  suitability_explanation: string;
  recommended_improvements: string[];
  existing_keywords: ExistingKeywordItem[];
  missing_keywords_intel: MissingKeywordIntelItem[];
  recommended_keywords: RecommendedKeywordItem[];
  scoring_method: string;
  evaluated_at: string;
}

export interface SourceAttribution {
  platform: string;
  source_url: string;
  external_id?: string | null;
  first_seen_at: string;
  last_seen_at: string;
}

export interface DiscoveredJob {
  id: number;
  job_url: string;
  canonical_url: string;
  platform: string;
  external_id: string | null;
  title: string;
  company_name: string;
  location: string;
  country: string;
  region_scope: string;
  work_mode: string;
  employment_type: string;
  experience_min_years: number | null;
  experience_max_years: number | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  salary_text: string | null;
  salary_display_primary: string;
  salary_display_secondary: string | null;
  inr_equivalent_lpa: string | null;
  fx_date: string | null;
  fx_provider: string | null;
  description_preview: string;
  description: string;
  job_category?: string;
  job_status?: string;
  scam_risk_level?: string;
  scam_risk_flags?: string[];
  posted_at: string | null;
  discovered_at: string;
  first_seen_at?: string | null;
  last_updated_at?: string | null;
  last_seen_at?: string | null;
  last_verified_at?: string | null;
  source_attributions?: SourceAttribution[];
  is_saved: boolean;
  evaluation: JobEvaluation | null;
  tracker_status: string | null;
}

export interface DiscoverJobsSummary {
  resume_id: number;
  searched_titles: string[];
  sources_queried: string[];
  source_warnings: string[];
  total_fetched: number;
  newly_stored: number;
  duplicates_skipped: number;
  jobs: DiscoveredJob[];
}

export interface TailoredResume {
  id: number;
  original_resume_id: number;
  original_resume_filename: string;
  original_resume_text: string;
  job_id: number;
  job_title: string;
  company_name: string;
  version_label: string;
  candidate_name: string;
  contact_line: string;
  target_headline: string;
  tailored_summary: string;
  highlighted_skills: string[];
  tailored_experience: ExperienceItem[];
  tailored_projects: ProjectItem[];
  education: EducationItem[];
  cover_letter: string;
  keyword_coverage_before: number;
  keyword_coverage_after: number;
  keywords_added: string[];
  change_log: string[];
  model_used: string;
  created_at: string;
}

export interface ScreeningQuestionAnswer {
  question: string;
  answer: string;
}

export interface ApplicationPackage {
  id: number;
  job_id: number;
  job_title: string;
  company_name: string;
  job_url: string;
  platform: string;
  resume_id: number;
  tailored_resume_id: number | null;
  resume_version_label: string;
  mode: string;
  cover_letter: string;
  screening_answers: ScreeningQuestionAnswer[];
  autofill_fields: Record<string, string>;
  authorized_api_eligible: boolean;
  eligibility_reason: string;
  user_authorized: boolean;
  authorized_at: string | null;
  submission_status: string;
  confirmation_id: string | null;
  created_at: string;
}

export interface JobHunterDashboard {
  active_resume_id: number | null;
  resume_profile: ResumeProfile | null;
  total_discovered: number;
  posted_last_24h_count: number;
  high_match_80_plus_count: number;
  needs_improvement_count: number;
  saved_jobs_count: number;
  applied_jobs_count: number;
  latest_discovered_jobs: DiscoveredJob[];
  highest_matching_jobs: DiscoveredJob[];
  posted_last_24h_jobs: DiscoveredJob[];
  high_compatibility_jobs: DiscoveredJob[];
  needs_improvement_jobs: DiscoveredJob[];
  saved_jobs: DiscoveredJob[];
  applied_jobs_progress: Record<string, number>;
  sources_status: JobSourceStatus[];
}

export interface ActivityItem {
  id: string;
  module: 'resume' | 'ats' | 'improver' | 'job_match' | 'interview' | 'application';
  title: string;
  subtitle: string;
  score: number | null;
  created_at: string;
}

export interface DashboardOverview {
  total_resumes: number;
  total_analyses: number;
  avg_resume_score: number | null;
  total_ats_checks: number;
  avg_ats_score: number | null;
  total_improvements: number;
  total_job_matches: number;
  avg_match_score: number | null;
  interview_progress: {
    total_sessions: number;
    total_questions: number;
    answered_questions: number;
    completion_rate_pct: number;
    avg_evaluation_score: number | null;
  };
  total_applications: number;
  applications_by_status: Record<string, number>;
  recent_analyses: ResumeAnalysis[];
  recent_activities: ActivityItem[];
}
