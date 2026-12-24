import { ArrowRight, ArrowUpRight, BookOpen, GraduationCap, Medal, Users } from 'lucide-react';
import type { AdminStats, AdminStudentItem } from '../../services/adminService';

interface OverviewProps {
  stats: AdminStats;
  knowledgeCount: number;
  students: AdminStudentItem[];
  filtered: boolean;
  loading: boolean;
  openList: (filters?: {faculty?: string; tuition?: string}) => void;
  openStudent: (student: AdminStudentItem) => void;
  openKnowledge: () => void;
}

export function AdminOverview({stats, knowledgeCount, students, filtered, loading, openList, openStudent, openKnowledge}: OverviewProps) {
  const {totalStudents, completedTuitionCount, debtStudentsCount, facultyCounts} = stats;
  const paid = totalStudents ? 100 * completedTuitionCount / totalStudents : 0;
  const faculties = [...stats.facultiesList].sort((a,b) => (facultyCounts?.[b] ?? 0) - (facultyCounts?.[a] ?? 0));
  const max = facultyCounts?.[faculties[0]] || 1;
  return (
    <div className="adm-overview">
      {stats.isDemo && <p role="alert" className="adm-warning">Không tải được thống kê từ máy chủ. Các chỉ số bên dưới là dữ liệu mẫu.</p>}
      <div className="adm-kpis">
        <button className="adm-card adm-total" onClick={() => openList({})}>
          <svg viewBox="0 0 270 120" preserveAspectRatio="none" aria-hidden="true">
            {Array.from({length: 18}, (_, i) => <path key={i} d={`M-20 ${80+i*4} Q80 ${175-i*2} 165 ${95+i*2} T300 ${10+i*5}`}/>)}
          </svg>
          <span><Users/>Tổng sinh viên<ArrowUpRight/></span>
          <strong>{totalStudents.toLocaleString('vi-VN')}</strong>
        </button>
        <div className="adm-card adm-gpa">
          <span><GraduationCap/>GPA trung bình</span>
          <strong>{totalStudents ? stats.averageGpa4.toFixed(2) : '—'} <small>/ 4.0</small></strong>
        </div>
        <div className="adm-card adm-points">
          <span><Medal/>Rèn luyện trung bình</span>
          <strong>{totalStudents ? stats.averageTrainingPoint.toFixed(1) : '—'} <small>/ 100</small></strong>
        </div>
        <button className="adm-card adm-kb" onClick={openKnowledge}>
          <span><BookOpen/>Kho tri thức<ArrowUpRight/></span>
          <strong>{knowledgeCount.toLocaleString('vi-VN')} <small>mục</small></strong>
        </button>
      </div>
      <div className="adm-charts">
        <section className="adm-card adm-faculty">
          <div className="adm-heading">
            <h2>Sinh viên theo khoa</h2><span>{stats.totalFaculties} khoa</span>
          </div>
          <div className="adm-bars">
            {!faculties.length && <p>Chưa có dữ liệu khoa.</p>}
            {faculties.map(name => {
              const count = facultyCounts?.[name];
              return <button key={name} onClick={() => openList({faculty: name})} title={'Xem sinh viên khoa ' + name}>
                <span>{name}</span>
                {typeof count === 'number' && <>
                  <span className="adm-track"><span style={{width: 100 * count / max + '%'}}/></span>
                  <b>{count.toLocaleString('vi-VN')}</b>
                </>}
                <ArrowUpRight size={15}/>
              </button>;
            })}
          </div>
        </section>
        <section className="adm-card adm-fees">
          <h2>Tình hình học phí</h2>
          <div className="adm-breakdown">
            <div className="adm-ring">
              <svg viewBox="0 0 120 120" aria-hidden="true">
                <circle cx="60" cy="60" r="50" stroke={totalStudents ? 'var(--due)' : '#eef2f6'}/>
                <circle cx="60" cy="60" r="50" pathLength="100" stroke="var(--brand)" strokeDasharray={paid + ' 100'}/>
              </svg>
              <strong>{totalStudents ? paid.toLocaleString('vi-VN', {maximumFractionDigits: 1}) + '%' : '—'}</strong>
              <small>Đã đóng đủ</small>
            </div>
            <div className="adm-legend">
              <button onClick={() => openList({tuition: 'Đã hoàn thành'})}><span>Đã đóng đủ</span><b>{completedTuitionCount} sinh viên</b></button>
              <button onClick={() => openList({tuition: 'Còn nợ'})}><span>Còn nợ</span><b>{debtStudentsCount} sinh viên</b></button>
            </div>
          </div>
          <button className="adm-debt" onClick={() => openList({tuition: 'Còn nợ'})}>
            Tổng công nợ <b>{stats.totalDebtAmount.toLocaleString('vi-VN')} đ</b><ArrowRight size={17}/>
          </button>
        </section>
      </div>
      <section className="adm-card adm-preview">
        <div className="adm-heading">
          <h2>{filtered ? 'Sinh viên đã lọc' : 'Danh sách sinh viên'}</h2>
          <button onClick={() => openList()}>Xem danh sách <ArrowRight size={16}/></button>
        </div>
        <div className="adm-person adm-columns" aria-hidden="true">
          <span>Sinh viên</span><span>Lớp</span><span>GPA</span><span>Rèn luyện</span><span>Học phí</span>
        </div>
        {loading || !students.length ? <p>{loading ? 'Đang tải danh sách…' : 'Không có sinh viên phù hợp.'}</p> :
          students.slice(0,5).map(st => (
            <button key={st.mssv} className="adm-person" onClick={() => openStudent(st)}>
              <span><span className="adm-initials">{st.name.trim().split(/\s+/).slice(-2).map(word => word[0]).join('')}</span>
                <span><b>{st.name}</b><small>{st.mssv}</small></span>
              </span>
              <span>{st.classId}</span><span>{st.gpa4.toFixed(2)}</span><span>{st.trainingPoint}</span>
              <span><span className={st.debtAmount > 0 ? 'adm-unpaid' : 'adm-paid'}>{st.debtAmount > 0 ? 'Còn nợ' : 'Đã đóng đủ'}</span></span>
              <ArrowUpRight size={16}/>
            </button>
          ))}
      </section>
    </div>
  );
}
