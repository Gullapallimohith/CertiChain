import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { ThemeProvider } from './context/ThemeContext'
import ProtectedRoute from './components/common/ProtectedRoute'
import PublicLayout from './layouts/PublicLayout'
import LandingPage from './pages/LandingPage'
import AboutPage from './pages/AboutPage'
import InstitutionDirectoryPage from './pages/InstitutionDirectoryPage'
import FaqPage from './pages/FaqPage'
import ContactPage from './pages/ContactPage'
import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'
import InstitutionRegisterPage from './pages/InstitutionRegisterPage'
import AcceptInvitePage from './pages/AcceptInvitePage'
import PublicVerifyPage from './pages/PublicVerifyPage'
import ReceiptValidationPage from './pages/ReceiptValidationPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import ResetPasswordPage from './pages/ResetPasswordPage'
import PrivacyPolicyPage from './pages/PrivacyPolicyPage'
import TermsPage from './pages/TermsPage'
import OAuthCallbackPage from './pages/OAuthCallbackPage'
import OAuthOnboardingPage from './pages/OAuthOnboardingPage'
import SuperAdminDashboard from './dashboards/admin/SuperAdminDashboard'
import InstitutionDashboard from './dashboards/institution/InstitutionDashboard'
import StudentDashboard from './dashboards/student/StudentDashboard'
import EmployerDashboard from './dashboards/employer/EmployerDashboard'

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
        <Routes>
          <Route element={<PublicLayout />}>
            <Route path="/" element={<LandingPage />} />
            <Route path="/about" element={<AboutPage />} />
            <Route path="/institutions" element={<InstitutionDirectoryPage />} />
            <Route path="/directory" element={<InstitutionDirectoryPage />} />
            <Route path="/faq" element={<FaqPage />} />
            <Route path="/contact" element={<ContactPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/register-institution" element={<InstitutionRegisterPage />} />
            <Route path="/accept-invite" element={<AcceptInvitePage />} />
            <Route path="/oauth/callback" element={<OAuthCallbackPage />} />
            <Route path="/oauth/onboarding" element={<OAuthOnboardingPage />} />
            <Route path="/auth/onboarding" element={<OAuthOnboardingPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/privacy" element={<PrivacyPolicyPage />} />
            <Route path="/terms" element={<TermsPage />} />
            <Route path="/verify" element={<PublicVerifyPage />} />
            <Route path="/verify/:certificateCode" element={<PublicVerifyPage />} />
            <Route path="/receipts" element={<ReceiptValidationPage />} />
            <Route path="/receipts/validate" element={<ReceiptValidationPage />} />
            <Route path="/receipts/:receiptCode" element={<ReceiptValidationPage />} />
          </Route>

          <Route
            path="/dashboard/admin"
            element={
              <ProtectedRoute allowedRoles={['SUPER_ADMIN']}>
                <SuperAdminDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/institution"
            element={
              <ProtectedRoute allowedRoles={['INSTITUTION']}>
                <InstitutionDashboard />
              </ProtectedRoute>
            }
          />

          <Route
            path="/dashboard/student"
            element={
              <ProtectedRoute allowedRoles={['STUDENT']}>
                <StudentDashboard />
              </ProtectedRoute>
            }
          />
          <Route path="/dashboard/employer" element={<EmployerDashboard />} />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
    </ThemeProvider>
  )
}
