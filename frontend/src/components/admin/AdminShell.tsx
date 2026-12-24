import { useRef, useState, type ReactNode } from 'react';
import {
  BookOpen, Bot, ChevronRight, DatabaseBackup, LayoutDashboard, LogOut,
  Menu, PanelLeft, ShieldCheck, Users, X, CalendarDays,
} from 'lucide-react';
import '@fontsource-variable/inter';
import '@fontsource-variable/hanken-grotesk';
import './admin.css';

const pages = {
  overview: { label: 'Tổng quan', Icon: LayoutDashboard, title: 'Tổng quan', group: 'Quản lý' },
  students: { label: 'Sinh viên', Icon: Users, title: 'Quản lý sinh viên', group: 'Quản lý' },
  knowledge: { label: 'Kho tri thức', Icon: BookOpen, title: 'Kho tri thức AI', group: 'Trợ lý AI' },
  bot_config: { label: 'Cấu hình bot', Icon: Bot, title: 'Cấu hình và thử nghiệm bot', group: 'Trợ lý AI' },
  audit_logs: { label: 'Nhật ký & giám sát', Icon: ShieldCheck, title: 'Nhật ký và giám sát', group: 'Hệ thống' },
  backup_recovery: { label: 'Sao lưu & khôi phục', Icon: DatabaseBackup, title: 'Sao lưu và khôi phục', group: 'Hệ thống' },
};
export type AdminTab = keyof typeof pages;
const tabs = Object.keys(pages) as AdminTab[];

// A cable-stayed bridge on the waterfront, drawn at sidebar scale.
function Waterfront() {
  return (
    <svg className="adm-waterfront" aria-hidden="true" viewBox="0 0 240 155" fill="none">
      <circle cx="165" cy="66" r="34" fill="#d8f4ec"/>
      <g stroke="#9ed7cc" strokeWidth=".9">
        <path fill="#effaf7" d="M0 112V75h14v11h11V66h14v20h10V56h11v24h15v32h72V78h17V61h11v25h11V50h12v28h10V65h12v20h20v27Z"/>
        {[0,1,2,3,4,5,6].map(i => <path key={i} d={`M${5+i*12} 99 96 ${12+i*7} ${187-i*12} 99 M${177+i*7} 99 224 ${45+i*4} ${271-i*7} 99`}/>)}
        <path fill="#c4ebe1" d="M91 116l4-106h3l4 106h-4l-2-51-1 51zm130 0 2-73h3l3 73zM0 99h240v4H0z"/>
        {[0,1,2,3,4].map(i => <path key={i} transform={`translate(0 ${i*7})`} d="M-10 113q36-6 72 0t72 0 72 0 72 0"/>)}
      </g>
    </svg>
  );
}

interface ShellProps {
  active: AdminTab;
  onSelect: (page: AdminTab) => void;
  onLogout: () => void;
  counts: Partial<Record<AdminTab, number>>;
  actions?: ReactNode;
  children: ReactNode;
}

export function AdminShell({active, onSelect, onLogout, counts, actions, children}: ShellProps) {
  const [compact, setCompact] = useState(false);
  const drawer = useRef<HTMLDialogElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const select = (page: AdminTab) => {
    drawer.current?.close();
    onSelect(page);
    window.scrollTo(0, 0);
    title.current?.focus({preventScroll: true});
  };
  const navigation = (mobile: boolean) => (
    <div className="adm-nav">
      <div className="adm-brand">
        <img src="/uth_logo.png" alt="UTH"/>
        {mobile && <button aria-label="Đóng menu" onClick={() => drawer.current?.close()}><X size={20}/></button>}
      </div>
      <nav aria-label="Quản trị">
        {tabs.map((key, i) => {
          const {label, group, Icon} = pages[key];
          return <div key={key}>
            {(!i || group !== pages[tabs[i-1]].group) && <div className="adm-group">{group}</div>}
            <button onClick={() => select(key)} title={label} aria-label={label}
              aria-current={active === key ? 'page' : undefined}>
              <Icon size={19}/><span>{label}</span>
              {counts[key] != null && <small>{counts[key]?.toLocaleString('vi-VN')}</small>}
            </button>
          </div>;
        })}
      </nav>
      <Waterfront/>
      <button className="adm-exit" onClick={onLogout} title="Đăng xuất" aria-label="Đăng xuất">
        <LogOut size={18}/><span>Đăng xuất</span>
      </button>
    </div>
  );
  return (
    <div className={'adm-shell' + (compact ? ' adm-compact' : '')}>
      <aside>{navigation(false)}</aside>
      <dialog ref={drawer} aria-label="Menu quản trị" onClick={e => {
        if (e.target === drawer.current) drawer.current.close();
      }}>{navigation(true)}</dialog>
      <div className="adm-work">
        <header className="adm-top">
          <button className="adm-collapse" aria-label="Thu gọn menu" aria-expanded={!compact} onClick={() => setCompact(!compact)}><PanelLeft size={19}/></button>
          <button className="adm-open" aria-label="Mở menu" onClick={() => drawer.current?.showModal()}><Menu size={21}/></button>
          <span className="adm-crumb">Quản trị <ChevronRight size={14}/></span>
          <strong>{pages[active].label}</strong>
          <span className="adm-date"><CalendarDays size={17}/>{new Date().toLocaleDateString('vi-VN', {
            weekday:'long', day:'2-digit', month:'2-digit', year:'numeric', timeZone:'Asia/Ho_Chi_Minh',
          })}</span>
          <div className="adm-account"><span>QT</span><div>Quản trị viên<small>Admin UTH</small></div></div>
        </header>
        <main className="adm-main">
          <div className="adm-title">
            <h1 tabIndex={-1} ref={title}>{pages[active].title}</h1>
            {actions && <div>{actions}</div>}
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}
