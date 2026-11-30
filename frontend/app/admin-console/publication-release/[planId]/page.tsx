import EditorialRelease from "@/components/cms/EditorialRelease";

export default async function PublicationReleasePage({params}:{params:Promise<{planId:string}>}){
  const {planId}=await params;
  return <div className="stack" dir="rtl">
    <a className="cms-link" href="/admin-console">بازگشت به خانهٔ مدیریت</a>
    <h1>مانیفست انتشار</h1>
    <EditorialRelease planId={planId}/>
  </div>;
}
