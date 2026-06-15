import { useRef, useState } from 'react'
import { uploadFiles } from '@/api'

interface Props {
  onUploaded: (paths: string[]) => void
  uploadedCount: number
}

export default function FileUploadZone({ onUploaded, uploadedCount }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handle(files: FileList | null) {
    if (!files || files.length === 0) return
    const csvs = Array.from(files).filter(f => f.name.endsWith('.csv'))
    if (csvs.length === 0) { setError('Only .csv files accepted'); return }
    setLoading(true); setError(null)
    try {
      const paths = await uploadFiles(csvs)
      onUploaded(paths)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div
      className={`upload-zone ${dragging ? 'dragging' : ''}`}
      onClick={() => inputRef.current?.click()}
      onDragOver={e => { e.preventDefault(); setDragging(true) }}
      onDragLeave={() => setDragging(false)}
      onDrop={e => { e.preventDefault(); setDragging(false); handle(e.dataTransfer.files) }}
    >
      <input
        ref={inputRef}
        type="file"
        multiple
        accept=".csv"
        style={{ display: 'none' }}
        onChange={e => handle(e.target.files)}
      />
      {loading ? (
        <span>Uploading…</span>
      ) : uploadedCount > 0 ? (
        <span>✓ {uploadedCount} file{uploadedCount > 1 ? 's' : ''} loaded · click to change</span>
      ) : (
        <span>Drop CSV files here or click to upload</span>
      )}
      {error && <span className="upload-error">{error}</span>}
    </div>
  )
}
