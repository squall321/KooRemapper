import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from '@/shared/auth/AuthContext'
import { AppShell } from '@/shared/layout/AppShell'
import { Spinner } from '@/shared/ui/ui'
import { LoginPage } from '@/modules/auth/LoginPage'
import { DashboardPage } from '@/modules/dashboard/DashboardPage'
import { SessionsPage } from '@/modules/sessions/SessionsPage'
import { SessionDetailPage } from '@/modules/sessions/SessionDetailPage'
import { MeshViewerPage } from '@/modules/sessions/MeshViewerPage'
import { OperationsPage } from '@/modules/operations/OperationsPage'
import { TokensPage } from '@/modules/tokens/TokensPage'
import { AccountPage } from '@/modules/account/AccountPage'
import { SystemPage } from '@/modules/system/SystemPage'
import { OntologyPage } from '@/modules/ontology/OntologyPage'
import { UsersPage } from '@/modules/admin/UsersPage'
import { GuidePage } from '@/modules/guide/GuidePage'
import { JobsPage } from '@/modules/jobs/JobsPage'
import { JobPage } from '@/modules/jobs/JobPage'
import { ReportPage } from '@/modules/reports/ReportPage'
import { ReportsSearchPage } from '@/modules/reports/ReportsSearchPage'
import { ReportsComparePage } from '@/modules/reports/ReportsComparePage'
import { CaeFindPage } from '@/modules/reports/CaeFindPage'
import { CampaignsPage } from '@/modules/campaigns/CampaignsPage'
import { CampaignPage } from '@/modules/campaigns/CampaignPage'
import { AutoPage } from '@/modules/auto/AutoPage'
import { RecipesPage } from '@/modules/recipes/RecipesPage'
import { RecipePage } from '@/modules/recipes/RecipePage'
import { CorpusPage } from '@/modules/corpus/CorpusPage'

export function App() {
  const { user, loading } = useAuth()

  if (loading) {
    return (
      <div className="h-full grid place-items-center text-muted">
        <Spinner className="text-primary" />
      </div>
    )
  }

  if (!user) {
    return (
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    )
  }

  return (
    <Routes>
      <Route path="/login" element={<Navigate to="/" replace />} />
      <Route element={<AppShell />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/guide" element={<GuidePage />} />
        <Route path="/sessions" element={<SessionsPage />} />
        <Route path="/sessions/:id" element={<SessionDetailPage />} />
        <Route path="/sessions/:id/files/:fid/view" element={<MeshViewerPage />} />
        <Route path="/jobs" element={<JobsPage />} />
        <Route path="/jobs/:id" element={<JobPage />} />
        <Route path="/reports" element={<ReportsSearchPage />} />
        <Route path="/reports/compare" element={<ReportsComparePage />} />
        <Route path="/reports/cae" element={<CaeFindPage />} />
        <Route path="/reports/:id" element={<ReportPage />} />
        <Route path="/campaigns" element={<CampaignsPage />} />
        <Route path="/campaigns/:id" element={<CampaignPage />} />
        <Route path="/auto" element={<AutoPage />} />
        <Route path="/recipes" element={<RecipesPage />} />
        <Route path="/recipes/:name" element={<RecipePage />} />
        <Route path="/operations" element={<OperationsPage />} />
        <Route path="/corpus" element={<CorpusPage />} />
        <Route path="/tokens" element={<TokensPage />} />
        <Route path="/system" element={<SystemPage />} />
        <Route path="/ontology" element={<OntologyPage />} />
        <Route path="/account" element={<AccountPage />} />
        {user.is_system_admin && <Route path="/admin/users" element={<UsersPage />} />}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
