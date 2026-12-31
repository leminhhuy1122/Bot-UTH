import React, { useState } from 'react';
import {AcademicSource, type AcademicData} from './AcademicSource';
import { SemesterData } from '../../types/uth';

interface AcademicResultsProps {
  semesters?: SemesterData[] | any[];
}

export const AcademicResults: React.FC<AcademicResultsProps> = ({ semesters = [] }) => {
  return <AcademicSource compact back={() => window.scrollTo(0,0)}>
    {data => <TermResults data={data} semesters={semesters} />}
  </AcademicSource>;
};

function TermResults({data, semesters}: {data: AcademicData; semesters: any[]}) {
  const [selected, select] = useState(data.currentPosition ?? 1);
  const term = data.terms.find(t => t.semesterNumber === selected) ?? data.terms[0];
  const currentSemester = term.transcriptName && term.phase !== 'Chưa học tới'
    ? semesters.find(s => (s.semesterName || s.name || s.title) === term.transcriptName)
    : undefined;
  const gpa10 = currentSemester?.gpa10 ?? '—';
  const gpa4 = currentSemester?.gpa4 ?? '—';
  const cpa = currentSemester?.cumulativeGpa4 ?? currentSemester?.cpa ?? '—';
  const passedCredits = data.accumulated;
  const totalCredits = data.summary.totalRequiredCredits;
  const semesterCourses: any[] = currentSemester?.courses ?? [];
  const enrolledCourses = currentSemester?.courses ?? term.courses;
  const preview = term.phase === 'Chưa học tới';
  // Tỉ lệ hoàn thành cho biểu đồ Donut Card 2
  const progressPercent = Math.min(100, Math.round((Number(passedCredits) / Number(totalCredits)) * 100)) || 0;
  const circleCircumference = 2 * Math.PI * 60;
  const strokeDashoffset = circleCircumference - (circleCircumference * progressPercent) / 100;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mt-6 font-sans">
      <div className="lg:col-span-3 rounded-2xl bg-white border border-slate-200 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-bold text-teal-800">Lộ trình học tập · {data.major}</h3>
          <span className="text-sm text-slate-600">{data.current}{data.currentPosition ? " · Đang học kỳ " + data.currentPosition : ""}</span>
        </div>
        <div className="grid grid-cols-4 md:grid-cols-8 gap-1.5 mt-3" role="group" aria-label="Chọn kỳ trong chương trình khung">
          {data.terms.map(t => <button type="button" key={t.semesterNumber}
            aria-pressed={t.semesterNumber === selected} onClick={() => select(t.semesterNumber)}
            className={'rounded-xl py-2 border text-sm font-semibold ' + (t.semesterNumber === selected
             ? 'bg-teal-700 border-teal-700 text-white' : t.phase === 'Đang học' ? 'bg-teal-50 border-teal-500 text-teal-900' : 'border-slate-200 text-slate-700 hover:bg-slate-50')}>
            Kỳ {t.semesterNumber}<span className="block text-[11px] font-normal">{t.phase}</span>
          </button>)}
        </div>
        <p className="mt-3 text-sm text-slate-600">{term.name} · {term.transcriptName ?? (preview ? 'Môn dự kiến theo khung mô phỏng' : 'Chưa có bảng điểm chi tiết')}</p>
      </div>

      {!currentSemester && <div className="lg:col-span-3 rounded-2xl border border-slate-200 bg-white p-4">
        <h3 className="font-bold text-teal-800">{preview ? 'Môn dự kiến' : 'Môn theo khung'} · Kỳ {selected}</h3>
        <ul className="mt-2 divide-y divide-slate-100 text-sm text-slate-800">
          {term.courses.map(course => <li key={course.code} className="flex justify-between gap-3 py-3">
            <div>{course.name}
              <div className="text-xs text-slate-500">{course.code} · {course.electiveGroup ? 'Tự chọn ' + course.electiveGroup + ' (chọn 1)' : 'Bắt buộc'}
                {course.prerequisites && ' · Cần đạt ' + course.prerequisites}</div>
            </div>
            <span className="shrink-0 text-teal-800">{course.credits} TC</span>
          </li>)}
          {term.conditions?.map(name => <li className="py-2" key={name}>{name} · Điều kiện riêng</li>)}
        </ul>
      </div>}
      {currentSemester && <>
      {/* ================= CARD 1: KẾT QUẢ HỌC TẬP ================= */}
      <div className="bg-white rounded-2xl p-4 sm:p-6 shadow-xs border border-slate-200/80 flex flex-col justify-between min-h-[350px] sm:h-[390px]">
        <div className="flex items-center justify-between pb-3.5 border-b border-slate-100 min-h-[46px]">
          <h3 className="text-base font-bold text-[#00695c] tracking-tight">
            Kết quả học tập · Kỳ {selected}
          </h3>

        </div>

        <div className="pt-3 space-y-3 flex-1 flex flex-col justify-between">
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-200/70">
              <span className="text-slate-500 text-[11px] block">ĐTB HK (hệ 10):</span>
              <span className="text-sm font-bold text-[#00695c]">{gpa10}</span>
            </div>
            <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-200/70">
              <span className="text-slate-500 text-[11px] block">ĐTB HK (hệ 4):</span>
              <span className="text-sm font-bold text-[#00695c]">{gpa4}</span>
            </div>
            <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-200/70">
              <span className="text-slate-500 text-[11px] block">Điểm tích lũy (CPA):</span>
              <span className="text-sm font-bold text-[#00695c]">{cpa} / 4.0</span>
            </div>
            <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-200/70">
              <span className="text-slate-500 text-[11px] block">Tín chỉ đạt trong kỳ:</span>
              <span className="text-sm font-bold text-[#00695c]">{currentSemester.passedCredits} / {currentSemester.registeredCredits}</span>
            </div>
          </div>

          {semesterCourses.length > 0 ? (
            <div className="rounded-xl border border-slate-100 overflow-hidden flex-1 overflow-y-auto max-h-[160px] [&::-webkit-scrollbar]:w-1 [&::-webkit-scrollbar-thumb]:bg-slate-200 [&::-webkit-scrollbar-thumb]:rounded-full">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-[11px] text-slate-600 font-semibold sticky top-0">
                  <tr>
                    <th className="py-2 px-2.5">Môn học</th>
                    <th className="py-2 px-1 text-center">TC</th>
                    <th className="py-2 px-1 text-center">Điểm 10</th>
                    <th className="py-2 px-2 text-center">Điểm chữ</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {semesterCourses.map((c: any, idx: number) => (
                    <tr key={c.id || c.courseCode || idx} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-2 px-2.5 font-medium text-slate-800 truncate max-w-[150px]">
                        {c.courseName || c.name || c.subjectName}
                      </td>
                      <td className="py-2 px-1 text-center text-slate-600">{c.credits ?? c.soTinChi ?? '—'}</td>
                      <td className="py-2 px-1 text-center font-bold text-[#00695c]">
                        {c.score10 ?? c.totalScore ?? c.diem10 ?? '-'}
                      </td>
                      <td className="py-2 px-2 text-center font-semibold text-emerald-600">
                        {c.scoreLetter ?? c.grade ?? c.letterGrade ?? c.diemChu ?? '-'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="flex-1 flex flex-col items-center justify-center py-6 text-center">
              <p className="text-xs text-slate-400 font-medium">Chưa có bảng điểm chi tiết cho kỳ này</p>
            </div>
          )}
        </div>
      </div>

      {/* ================= CARD 2: TIẾN ĐỘ HỌC TẬP ================= */}
      <div className="bg-white rounded-2xl p-4 sm:p-6 shadow-xs border border-slate-200/80 flex flex-col justify-between min-h-[350px] sm:h-[390px]">
        <div className="flex items-center justify-between pb-3.5 border-b border-slate-100 min-h-[46px]">
          <h3 className="text-base font-bold text-[#00695c] tracking-tight">
            Tiến độ toàn khóa
          </h3>
          <span className="text-xs font-semibold px-2.5 py-1 rounded-lg bg-teal-50 text-[#00695c] border border-teal-100/60">
            Đạt {progressPercent}%
          </span>
        </div>

        <div className="flex-1 flex items-center justify-center relative my-2">
          <svg className="w-52 h-52 transform -rotate-90" viewBox="0 0 160 160">
            <circle cx="80" cy="80" r="60" stroke="#e2e8f0" strokeWidth="15" fill="transparent" />
            <circle
              cx="80"
              cy="80"
              r="60"
              stroke="#00897b"
              strokeWidth="15"
              fill="transparent"
              strokeDasharray={circleCircumference}
              strokeDashoffset={strokeDashoffset}
              strokeLinecap="round"
              className="transition-all duration-700 ease-out"
            />
          </svg>

          <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-xs font-semibold text-slate-600">Đã đạt:</span>
            <span className="text-2xl font-black text-slate-900 mt-0.5 tracking-tight">
              {passedCredits}/{totalCredits}
            </span>
          </div>
        </div>

        <div className="text-center pt-2">
          <span className="text-[11.5px] text-slate-500 font-medium">
            Tỉ lệ hoàn thành: <span className="font-bold text-[#00695c]">{progressPercent}%</span>
          </span>
        </div>
      </div>

      {/* ================= CARD 3: LỚP HỌC PHẦN (ĐÃ LÀM GỌN & ĐẸP) ================= */}
      <div className="bg-white rounded-2xl p-4 sm:p-6 shadow-xs border border-slate-200/80 flex flex-col justify-between min-h-[350px] sm:h-[390px]">
        {/* Header: Tiêu đề & Chọn học kỳ */}
        <div className="flex items-center justify-between pb-3.5 border-b border-slate-100 min-h-[46px]">
          <h3 className="text-base font-bold text-[#00695c] tracking-tight">
            Lớp học phần · Kỳ {selected}
          </h3>

        </div>

        {/* Khung bảng môn học: Có padding tránh thanh cuộn và kẻ sọc xen kẽ */}
        <div className="mt-3 flex-1 overflow-hidden flex flex-col">
          {enrolledCourses.length > 0 ? (
            <div className="flex-1 overflow-y-auto pr-1 rounded-xl border border-slate-100/80 [&::-webkit-scrollbar]:w-1.5 [&::-webkit-scrollbar-track]:bg-transparent [&::-webkit-scrollbar-thumb]:bg-slate-200 [&::-webkit-scrollbar-thumb]:rounded-full hover:[&::-webkit-scrollbar-thumb]:bg-slate-300">
              <table className="w-full text-xs table-fixed">
                <thead className="bg-slate-50/90 text-slate-600 font-bold border-b border-slate-200/70 sticky top-0 z-10">
                  <tr>
                    <th className="py-2.5 px-3 text-left font-bold text-[12px]">Môn học</th>
                    <th className="py-2.5 px-3 text-right font-bold w-20 text-[12px]">Tín chỉ</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {enrolledCourses.map((c: any, idx: number) => (
                    <tr
                      key={c.id || c.courseCode || idx}
                      className={`transition-colors ${idx % 2 === 0 ? 'bg-slate-50/60' : 'bg-white'
                        } hover:bg-teal-50/50`}
                    >
                      <td className="py-2.5 px-3 text-slate-700 font-medium leading-snug">
                        {c.courseName || c.name || c.subjectName}
                      </td>
                      <td className="py-2.5 px-3 text-right font-bold text-slate-800">
                        {c.credits ?? c.soTinChi ?? '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="flex items-center justify-center h-48 text-center text-xs text-slate-400">
              Không có dữ liệu lớp học phần cho học kỳ này.
            </div>
          )}
        </div>
      </div>

      </>}
    </div>
  );
};