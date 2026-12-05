import { notFound } from 'next/navigation'
import { sections } from '@/lib/navigation'
import { StudioSection } from '@/components/studio-section'
export default async function Page({params}: {params: Promise<{section:string}>}) {
  const {section} = await params
  const match = sections.find(([key]) => key === section)
  if (!match) notFound()
  return <StudioSection section={match[0]} title={match[1]}/>
}
