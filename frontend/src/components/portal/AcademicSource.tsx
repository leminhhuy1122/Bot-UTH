import React, {useEffect, useState} from 'react';
import {apiUrl} from '../../config/apiConfig';
import type {CurriculumSemester, CurriculumSummary} from '../../types/curriculum';
import type {WaitingCourse} from '../../types/courseRegistration';

export interface AcademicData {
  currentPosition?: number | null; version:string; major:string; cohort:string; upcoming:string; current:string;
  summary:CurriculumSummary; terms:CurriculumSemester[];
  price:number; offers:(WaitingCourse & {blocked:boolean})[];
  window:{registration:string;adjustment:string}; reconciled:number; accumulated:number;
}

export function AcademicSource({children,back,compact}:{compact?: boolean; children:(data:AcademicData)=>React.ReactNode;back:()=>void}) {
  const session = localStorage.getItem('uth_jwt_token');
  const [value,setValue]=useState<{session:string|null; data?:AcademicData;error?:string}>();
  const [attempt,retry]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    fetch(apiUrl('/api/v1/student/academic'),{headers:{Authorization:'Bearer '+session},signal:controller.signal,cache:'no-store'})
      .then(async res=>{
        if(!res.ok) throw new Error(res.status===401?'Phiên đăng nhập đã hết hạn.':'Chưa tải được chương trình của bạn.');
        return res.json();
      })
      .then(data=>{if(!controller.signal.aborted)setValue({session,data});})
      .catch(error=>{if(!controller.signal.aborted)setValue({session,error:error.message});});
    return ()=>controller.abort();
  },[session,attempt]);
  if(!value || value.session!==session || !value.data) return <div className="p-6 text-center" role="status">
    {value?.session === session && value.error ? <>{value.error} <button className="underline" onClick={()=>retry(x=>x+1)}>Thử lại</button></> : 'Đang tải dữ liệu học vụ…'}
    <button className="ml-4 text-teal-800 underline" onClick={back}>Quay lại</button>
  </div>;
  const data=value.data;
  if (compact) return <>{children(data)}</>;
  return <section>
    <div className="mx-auto max-w-7xl rounded-xl border border-teal-200 bg-teal-50 px-5 py-3 text-sm text-teal-950">
      <strong>UTH Demo · Mô phỏng học vụ</strong> · {data.major} · Khóa {data.cohort} · {data.current}{data.currentPosition ? " · Kỳ " + data.currentPosition : ""}
      <div>Đã tích lũy {data.accumulated}/{data.summary.totalRequiredCredits} TC. Bảng điểm chi tiết đối chiếu được {data.reconciled} TC. Môn chưa đối soát cần kiểm tra thêm.</div>
    </div>
    {children(data)}
  </section>;
}
