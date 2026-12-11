export type Upload = {file: File; path: string}

async function entries(entry: FileSystemEntry): Promise<Upload[]> {
  if (entry.isFile) {
    const file = await new Promise<File>((resolve, reject) =>
      (entry as FileSystemFileEntry).file(resolve, reject))
    return [{file, path: entry.fullPath.replace(/^\//, '')}]
  }
  const reader = (entry as FileSystemDirectoryEntry).createReader()
  const results: Upload[] = []
  while (true) {
    const batch = await new Promise<FileSystemEntry[]>((resolve, reject) => reader.readEntries(resolve, reject))
    if (!batch.length) return results
    for (const child of batch) results.push(...await entries(child))
  }
}

export async function dropped(data: DataTransfer): Promise<Upload[]> {
  const roots = Array.from(data.items, item => item.webkitGetAsEntry?.())
  const files = Array.from(data.files, file => ({file, path: file.name}))
  if (!roots.some(Boolean)) return files
  const result: Upload[] = []
  for (const entry of roots) if (entry) result.push(...await entries(entry))
  return result
}
