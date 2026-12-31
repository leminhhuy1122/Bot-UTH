export interface CurriculumCourse {
  code: string;
  name: string;
  prerequisites: string;
  credits: number;
  electiveGroup: string;
  groupRequiredCredits: number | null;
  isPassed: boolean;
  status?: 'Đã đạt' | 'Chưa đạt' | 'Chưa đối soát';
  isStarred?: boolean;
}

export interface CurriculumSemester {
  conditions?: string[];
  semesterNumber: number;
  name: string;
  totalCredits: number;
  courses: CurriculumCourse[];
}

export interface CurriculumSummary {
  totalRequiredCredits: number;
  totalCompulsoryCredits: number;
  totalElectiveCredits: number;
}

