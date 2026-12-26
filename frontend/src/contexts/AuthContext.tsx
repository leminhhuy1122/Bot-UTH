import React, { createContext, useContext, useState, useEffect } from 'react';
import { StudentProfile } from '../types/uth';
import { timedFetch } from '../services/backendStatus';
import { clearStudentCache } from '../services/studentService';
import { initialStudentProfile } from '../data/mockData';
import { loginApi, quickLoginApi, logoutApi, verifyParentApi } from '../services/authService';

export type UserRole = 'guest' | 'student' | 'admin' | 'parent';

export interface UserSession {
  role: UserRole;
  student?: StudentProfile;
  parentStudent?: any;
  username?: string;
  loginTime: string;
  fetchedAt?: number;
}

interface AuthContextType {
  role: UserRole;
  session: UserSession;
  isLoggedIn: boolean;
  loginAsStudent: (mssv: string, password?: string) => Promise<UserRole>;
  loginAsAdmin: (password?: string) => Promise<void>;
  loginAsParent: (mssv: string, birthDate: string) => Promise<any>;
  quickLoginStudent: () => Promise<void>;
  quickLoginAdmin: () => Promise<void>;
  continueAsGuest: () => void;
  updateStudentProfile: (updatedProfile: Partial<StudentProfile>) => void;
  logout: () => void;
  sessionExpired: boolean;
  expireSession: () => void;
}

const GUEST_SESSION: UserSession = {
  role: 'guest',
  loginTime: new Date().toISOString(),
};

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  // Khôi phục phiên làm việc (Session Persistence): Tự động duy trì trạng thái khi người dùng nhấn F5
  const [session, setSession] = useState<UserSession>(() => {
    try {
      const isAuth = localStorage.getItem('uth_session_auth') === 'true';
      const savedRole = localStorage.getItem('uth_user_role') as UserRole;
      const savedData = localStorage.getItem('uth_session_data');

      if (isAuth && savedRole && savedRole !== 'guest' && savedData) {
        const parsed = JSON.parse(savedData) as UserSession;
        if (parsed && parsed.role === savedRole) {
          return parsed;
        }
      }
    } catch (e) {
      console.warn('Lỗi khôi phục phiên đăng nhập từ LocalStorage:', e);
    }
    return GUEST_SESSION;
  });

  const [restore, setRestore] = useState<'checking' | 'offline' | 'done'>(
    () => session.role === 'student' ? 'checking' : 'done',
  );
  const [sessionExpired, setSessionExpired] = useState(false);

  // Verify the saved identity before mounting any student view, even with fresh cached data.
  useEffect(() => {
    if (restore !== 'checking') return;
    let active = true;
    const token = localStorage.getItem('uth_jwt_token');
    async function verify() {
      if (!token) return expireSession();
      try {
        const { response, data } = await timedFetch('/api/v1/auth/me', {
          headers: { Authorization: `Bearer ${token}` },
        }, 20000);
        if (!active) return;
        if (token !== localStorage.getItem('uth_jwt_token')) return window.location.reload();
        if (response.status === 401 || (response.ok && data?.authenticated === false)) {
          return expireSession();
        }
        if (!response.ok || data?.authenticated !== true) throw new Error('Session unavailable');
        if (data.user?.role !== 'student' || !data.student?.mssv ||
            data.student.mssv !== session.student?.mssv) return expireSession();
        setSession(prev => ({ ...prev, student: data.student, fetchedAt: 0 }));
        setRestore('done');
      } catch {
        if (active) setRestore('offline');
      }
    }
    void verify();
    return () => { active = false; };
  }, [restore]);

  // Tự động kiểm tra và đồng bộ Token hợp lệ cho Admin nếu đang trong phiên Admin
  useEffect(() => {
    if (session.role !== 'guest' && restore === 'done') setSessionExpired(false);
    if (session.role === 'admin') {
      const currentAdminToken = localStorage.getItem('uth_admin_jwt_token');
      if (!currentAdminToken) {
        quickLoginApi('admin').then((res) => {
          if (res?.token) {
            localStorage.setItem('uth_admin_jwt_token', res.token);
            localStorage.setItem('uth_jwt_token', res.token);
          }
        }).catch((e) => {
          console.warn('Lỗi auto-recovery token cho phiên Admin:', e);
        });
      }
    }
  }, [session.role]);

  // Luôn đồng bộ dữ liệu session vào LocalStorage để chống mất phiên khi F5
  useEffect(() => {
    try {
      if (session.role !== 'guest') {
        localStorage.setItem('uth_session_data', JSON.stringify(session));
        localStorage.setItem('uth_user_role', session.role);
        localStorage.setItem('uth_session_auth', 'true');
      } else {
        localStorage.removeItem('uth_session_data');
        localStorage.removeItem('uth_session_auth');
        localStorage.setItem('uth_user_role', 'guest');
      }
    } catch (e) {
      console.warn('Không thể đồng bộ LocalStorage:', e);
    }
  }, [session]);

  const loginAsStudent = async (mssvOrUsername: string, password?: string): Promise<UserRole> => {
    const res = await loginApi(mssvOrUsername, password);
    const isUserAdmin = res.user?.role === 'admin';

    if (isUserAdmin) {
      const newSession: UserSession = {
        role: 'admin',
        username: 'Quản Trị Viên Hệ Thống UTH',
        loginTime: new Date().toISOString(),
      };
      localStorage.setItem('uth_user_role', 'admin');
      localStorage.setItem('uth_session_auth', 'true');
      localStorage.setItem('uth_session_data', JSON.stringify(newSession));
      if (res.token) {
        localStorage.setItem('uth_admin_jwt_token', res.token);
        localStorage.setItem('uth_jwt_token', res.token);
      }
      setSession(newSession);
      return 'admin';
    }

    // Đăng nhập Sinh viên thành công với dữ liệu thật từ máy chủ / CSDL Neon
    const studentData = res.student || {
      ...initialStudentProfile,
      mssv: mssvOrUsername,
      name: res.user?.username || mssvOrUsername,
    };

    const newSession: UserSession = {
      role: 'student',
      student: studentData,
      loginTime: new Date().toISOString(),
      fetchedAt: Date.now(),
    };

    localStorage.setItem('uth_user_role', 'student');
    localStorage.setItem('uth_session_auth', 'true');
    localStorage.setItem('uth_session_data', JSON.stringify(newSession));
    if (res.token) {
      localStorage.setItem('uth_student_jwt_token', res.token);
      localStorage.setItem('uth_jwt_token', res.token);
    }
    setSession(newSession);
    return 'student';
  };

  const loginAsAdmin = async (password?: string) => {
    const role = await loginAsStudent('admin', password || 'Admin@123');
    if (role !== 'admin') throw new Error('Tài khoản không có quyền quản trị.');
  };

  const loginAsParent = async (mssv: string, birthDate: string): Promise<any> => {
    try {
      const res = await verifyParentApi(mssv, birthDate);
      const studentData = res.student;
      const newSession: UserSession = {
        role: 'parent',
        parentStudent: studentData,
        username: `Phụ huynh SV ${studentData?.name || mssv}`,
        loginTime: new Date().toISOString(),
      };
      localStorage.setItem('uth_user_role', 'parent');
      localStorage.setItem('uth_session_auth', 'true');
      localStorage.setItem('uth_session_data', JSON.stringify(newSession));
      localStorage.setItem('uth_parent_student', JSON.stringify(studentData));
      setSession(newSession);
      return res;
    } catch (err: any) {
      console.warn('Lỗi xác thực phụ huynh:', err.message);
      throw err;
    }
  };

  const quickLoginStudent = async () => {
    try {
      const res = await quickLoginApi('student');
      const studentData = res.student || initialStudentProfile;
      const newSession: UserSession = {
        role: 'student',
        student: studentData,
        loginTime: new Date().toISOString(),
        fetchedAt: Date.now(),
      };
      localStorage.setItem('uth_user_role', 'student');
      localStorage.setItem('uth_session_auth', 'true');
      localStorage.setItem('uth_session_data', JSON.stringify(newSession));
      setSession(newSession);
    } catch (e) {
      await loginAsStudent('056205001234');
    }
  };

  const quickLoginAdmin = async () => {
    await loginAsAdmin();
  };

  const continueAsGuest = () => {
    try {
      localStorage.setItem('uth_user_role', 'guest');
      localStorage.removeItem('uth_session_auth');
      localStorage.removeItem('uth_session_data');
      localStorage.removeItem('uth_jwt_token');
      localStorage.removeItem('uth_student_jwt_token');
      localStorage.removeItem('uth_admin_jwt_token');
      localStorage.removeItem('uth_parent_student');
    } catch (e) {
      console.warn('Không thể lưu LocalStorage:', e);
    }
    setSession(GUEST_SESSION);
  };

  const updateStudentProfile = (updatedProfile: Partial<StudentProfile>) => {
    setSession((prev) => {
      if (prev.role !== 'student' || !prev.student) return prev;
      const newStudent = { ...prev.student, ...updatedProfile };
      const newSession: UserSession = { ...prev, student: newStudent };
      try {
        localStorage.setItem('uth_session_data', JSON.stringify(newSession));
      } catch (e) {}
      return newSession;
    });
  };

  const logout = () => {
    clearStudentCache();
    void logoutApi();
    try {
      localStorage.removeItem('uth_user_role');
      localStorage.removeItem('uth_session_auth');
      localStorage.removeItem('uth_session_data');
      localStorage.removeItem('uth_jwt_token');
      localStorage.removeItem('uth_student_jwt_token');
      localStorage.removeItem('uth_admin_jwt_token');
      localStorage.removeItem('uth_parent_student');

      sessionStorage.removeItem('uth_user_role');
      sessionStorage.removeItem('uth_session_auth');
      sessionStorage.removeItem('uth_session_data');
      sessionStorage.removeItem('uth_jwt_token');
      sessionStorage.removeItem('uth_parent_student');

      Object.keys(sessionStorage).forEach((key) => {
        if (key.startsWith('uth_airplane_')) sessionStorage.removeItem(key);
      });
      Object.keys(localStorage).forEach((key) => {
        if (key.startsWith('uth_airplane_')) localStorage.removeItem(key);
      });
    } catch (e) {
      console.warn('Không thể xóa Storage:', e);
    }
    setSession(GUEST_SESSION);
  };

  function expireSession() {
    clearStudentCache();
    continueAsGuest();
    setSessionExpired(true);
    setRestore('done');
    window.history.replaceState(null, '', '/login');
  }

  if (restore !== 'done') {
    return <main role="status" className="p-8 text-center text-teal-800">
      {restore === 'checking' ? 'Đang xác minh phiên đăng nhập…' : (
        <>
          <p>Chưa thể kết nối để xác minh phiên đăng nhập.</p>
          <button className="mt-3 underline" onClick={() => setRestore('checking')}>Thử lại</button>
        </>
      )}
    </main>;
  }

  return (
    <AuthContext.Provider
      value={{
        sessionExpired, expireSession,
        role: session.role,
        session,
        isLoggedIn: session.role === 'student' || session.role === 'admin' || session.role === 'parent',
        loginAsStudent,
        loginAsAdmin,
        loginAsParent,
        quickLoginStudent,
        quickLoginAdmin,
        continueAsGuest,
        updateStudentProfile,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth phải được sử dụng bên trong AuthProvider');
  }
  return context;
};
