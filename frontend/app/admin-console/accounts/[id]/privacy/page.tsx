import PrivacyConsole from "@/components/cms/PrivacyConsole";

export default async function PrivacyPage({params,searchParams}:{params:Promise<{id:string}>;searchParams:Promise<{scope?:string|string[]}>}){
  const {id}=await params,userId=Number(id);
  if(!/^[1-9]\d*$/.test(id)||!Number.isSafeInteger(userId))return <p>شناسهٔ حساب معتبر نیست.</p>;
  const {scope}=await searchParams;
  const initialScope=scope==="account_summary"?"account_summary":"disorder_notes";
  return <PrivacyConsole key={id+":"+initialScope} userId={userId} initialScope={initialScope}/>;
}
