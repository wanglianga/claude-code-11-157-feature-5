// 文章讨论 / 值班办理 API 客户端与展示类型（与后端 /api/discussion 对应）
import { get, post } from './api'

export interface CitParagraph {
  paragraph_id: number
  para_no: string
  label: string
  cited_quote: string
  current_text: string
  correction: any | null
  correction_notice: string
}
export interface CitPost {
  post_id: number
  quote: string
  available: boolean
  current_status?: string
  removed_reason?: string
  notice?: string
  author_name?: string
}
export interface DNode {
  id: number
  parent_id: number | null
  root_id: number | null
  depth: number
  kind: 'post' | 'tombstone'
  status: string
  status_label: string
  content: string | null
  author_name: string | null
  author_verified: boolean
  author_badge: string
  identity_notice: string
  created_at: string
  moderated_at?: string | null
  child_count: number
  question_items: string[]
  answer_item_no: number | null
  cite_paragraph: CitParagraph | null
  cite_post: CitPost | null
  removed_reason?: string
  tombstone_text?: string
  children: DNode[]
}
export interface ArticleDetail {
  id: number
  manuscript_id: number
  code: string
  title: string
  direction: string
  summary: string
  admission_mode: string
  policy_version: string
  published_at: string
  paragraphs: { id: number; para_no: string; label: string; content: string; correction: any | null; latest_correction: any | null }[]
  authors: { user_id: number; name: string; role_label: string; is_corresponding: boolean }[]
  my_user_id: number
  my_is_article_author: boolean
}
export interface MyPost {
  id: number
  article_id: number
  parent_id: number | null
  content: string
  status: string
  status_label: string
  rule_flags: { code: string; label: string; match?: string }[]
  moderation_note: string
  hidden_reason: string
  removed_reason: string
  created_at: string
  moderated_at: string | null
  demo_tag: string
  question_items: string[]
  answer_item_no: number | null
  cite_paragraph_id: number | null
  cite_post_id: number | null
  intervals: { id: number; visible_from: string; visible_to: string | null; open_reason: string; close_reason: string }[]
  open_report_id: number | null
  can_defend: boolean
}
export interface ReportItem {
  id: number
  article_id: number
  post_id: number
  category: string
  category_label: string
  reason_detail: string
  evidence_text: string
  pause_requested: boolean
  self_reported: boolean
  status: string
  status_label: string
  verdict: string
  resolution_note: string
  created_at: string
  handled_at: string | null
  post_status: string
  post_status_label: string
  post_removed_reason: string
  defenses: { id: number; content: string; evidence_text: string; created_at: string; author_name?: string }[]
  reporter?: any
  post?: any
  handler_id?: number | null
}
export interface Notice {
  id: number
  user_id: number
  kind: string
  kind_label: string
  title: string
  body: string
  ref_type: string
  ref_id: number | null
  created_at: string
  read_at: string | null
  is_read: boolean
  recipient_name?: string
}
export interface AuditPayload {
  article: ArticleDetail
  posts: any[]
  reports: ReportItem[]
  corrections: any[]
  actions: any[]
  notices: Notice[]
  overview: { pending_posts: number; hidden_posts: number; open_reports: number; pending_corrections: number; flagged_pending_posts: number }
}

export const STATUS_COLOR: Record<string, string> = {
  pending: 'orange',
  public: 'green',
  hidden: 'orange',
  rejected: 'red',
  removed: 'gray',
  open: 'orange',
  upheld: 'red',
  dismissed: 'green',
  approved: 'green',
  pending_corr: 'orange',
}

export const CATEGORY_OPTIONS = [
  { value: 'privacy', label: '公开电话/住址等个人隐私' },
  { value: 'abuse', label: '攻击性辱骂/人身攻击' },
  { value: 'confidential', label: '未经同意的保密审稿片段' },
  { value: 'impersonation', label: '冒认作者/身份不符' },
  { value: 'spam', label: '广告/重复投稿' },
  { value: 'other', label: '其他违反公开讨论规则' },
]

export const meta = () => get<any>('/discussion/meta')
export const listArticles = () => get<{ articles: any[] }>('/discussion/articles')
export const getArticle = (id: number) => get<ArticleDetail>(`/discussion/articles/${id}`)
export const getTree = (id: number) => get<{ roots: DNode[]; total_public_nodes: number }>(`/discussion/articles/${id}/tree`)
export const createPost = (articleId: number, body: any) =>
  post<{ ok: boolean; post: MyPost; message: string }>(`/discussion/articles/${articleId}/posts`, body)
export const myPosts = (articleId?: number) =>
  get<{ posts: MyPost[] }>(`/discussion/my/posts${articleId ? `?article_id=${articleId}` : ''}`)
export const createReport = (postId: number, body: any) =>
  post<{ ok: boolean; report: ReportItem; message: string }>(`/discussion/posts/${postId}/reports`, body)
export const addDefense = (reportId: number, body: { content: string; evidence_text?: string }) =>
  post(`/discussion/reports/${reportId}/defense`, body)
export const myReports = () => get<{ reports: ReportItem[] }>('/discussion/my/reports')
export const myCorrections = () => get<{ corrections: any[] }>('/discussion/my/corrections')
export const createCorrection = (articleId: number, body: { paragraph_id: number; proposed_text: string; reason: string }) =>
  post(`/discussion/articles/${articleId}/corrections`, body)
export const inbox = () => get<{ notices: Notice[]; unread: number }>('/discussion/inbox')
export const unreadCount = () => get<{ unread: number }>('/discussion/inbox/unread-count')
export const markRead = (id: number) => post(`/discussion/inbox/${id}/read`)
export const markAllRead = () => post('/discussion/inbox/read-all', { all: true })
export const bootstrapDemo = () => post('/discussion/bootstrap-demo')

// ---- 编辑值班 ----
export const edOverview = () => get<AuditPayload['overview']>('/discussion/editor/overview')
export const edPosts = (status?: string) =>
  get<{ posts: any[] }>(`/discussion/editor/posts${status ? `?status=${status}` : ''}`)
export const edActPost = (id: number, action: 'approve' | 'reject' | 'hide' | 'restore' | 'remove', body: any) =>
  post(`/discussion/editor/posts/${id}/${action}`, body)
export const edReports = (status?: string) =>
  get<{ reports: ReportItem[] }>(`/discussion/editor/reports${status ? `?status=${status}` : ''}`)
export const edResolve = (id: number, body: { verdict: 'upheld' | 'dismissed'; post_action: string; note: string }) =>
  post(`/discussion/editor/reports/${id}/resolve`, body)
export const edCorrections = () => get<{ corrections: any[] }>('/discussion/editor/corrections')
export const edReviewCorrection = (id: number, body: { decision: 'approved' | 'rejected'; note: string }) =>
  post(`/discussion/editor/corrections/${id}/review`, body)
export const edAudit = (articleId: number) => get<AuditPayload>(`/discussion/editor/audit/${articleId}`)

export function fmtTime(s: string | null | undefined): string {
  if (!s) return ''
  return s.replace('T', ' ').slice(0, 16)
}
