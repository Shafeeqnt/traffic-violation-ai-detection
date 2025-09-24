<template>
  <div class="app">
    <header class="header">
      <h1>🚦 Traffic Violation Detection Dashboard</h1>
      <div class="status" :class="{ online: isOnline, offline: !isOnline }">
        {{ isOnline ? 'Backend Online' : 'Backend Offline' }}
      </div>
    </header>

    <!-- Upload Section -->
    <div class="upload-section">
      <h2>📤 Upload Image</h2>
      <div class="upload-area" :class="{ 'drag-over': isDragOver }" 
           @drop="handleDrop" 
           @dragover.prevent="isDragOver = true" 
           @dragleave="isDragOver = false">
        <input
          ref="fileInput"
          type="file"
          accept="image/*"
          @change="handleFileUpload"
          hidden
        />
        <div v-if="!selectedFile" class="upload-placeholder">
          <div class="upload-icon">📸</div>
          <p>Drop an image here or <button @click="$refs.fileInput.click()" class="link-button">browse</button></p>
          <p class="upload-hint">Supported formats: JPG, PNG, JPEG</p>
        </div>
        <div v-else class="file-selected">
          <div class="file-info">
            <span class="file-name">{{ selectedFile.name }}</span>
            <span class="file-size">({{ formatFileSize(selectedFile.size) }})</span>
          </div>
          <div class="upload-actions">
            <button @click="uploadImage" :disabled="isUploading" class="upload-btn">
              {{ isUploading ? 'Uploading...' : 'Upload & Analyze' }}
            </button>
            <button @click="clearSelection" class="clear-btn">Clear</button>
          </div>
        </div>
      </div>
      
      <div v-if="uploadMessage" class="message" :class="messageType">
        {{ uploadMessage }}
      </div>
    </div>

    <!-- Statistics -->
    <div class="stats-section">
      <div class="stat-card">
        <div class="stat-number">{{ violations.length }}</div>
        <div class="stat-label">Total Violations</div>
      </div>
      <div class="stat-card">
        <div class="stat-number">{{ helmetViolations }}</div>
        <div class="stat-label">Helmet Missing</div>
      </div>
      <div class="stat-card">
        <div class="stat-number">{{ tripleRidingViolations }}</div>
        <div class="stat-label">Triple Riding</div>
      </div>
    </div>

    <!-- Violations Table -->
    <div class="violations-section">
      <h2>🚨 Recent Violations</h2>
      <div v-if="isLoading" class="loading">Loading violations...</div>
      <div v-else-if="violations.length === 0" class="no-data">
        No violations detected yet. Upload an image to get started!
      </div>
      <div v-else class="table-container">
        <table class="violations-table">
          <thead>
            <tr>
              <th>ID</th>
              <th>Image</th>
              <th>Filename</th>
              <th>Violation Type</th>
              <th>Confidence</th>
              <th>Timestamp</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="violation in violations" :key="violation.id" class="violation-row">
              <td>{{ violation.id }}</td>
              <td>
                <div class="thumbnail-container">
                  <img 
                    :src="`http://localhost:8000${violation.image_url}`" 
                    :alt="violation.filename"
                    class="thumbnail"
                    @error="handleImageError"
                  />
                </div>
              </td>
              <td>{{ violation.filename }}</td>
              <td>
                <span class="violation-badge" :class="getViolationClass(violation.violation_type)">
                  {{ violation.violation_type }}
                </span>
              </td>
              <td>{{ (violation.confidence * 100).toFixed(1) }}%</td>
              <td>{{ formatTimestamp(violation.timestamp) }}</td>
              <td>
                <div class="action-buttons">
                  <button @click="showImage(violation)" class="view-btn" title="View Details">
                    👁️
                  </button>
                  <button @click="deleteViolation(violation.id)" class="delete-btn" title="Delete">
                    🗑️
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Image Preview Modal -->
    <div v-if="selectedViolation" class="modal-overlay" @click="closeModal">
      <div class="modal-content" @click.stop>
        <div class="modal-header">
          <h3>🔍 Violation Details</h3>
          <button @click="closeModal" class="close-btn">✕</button>
        </div>
        <div class="modal-body">
          <div class="violation-info">
            <div class="info-item">
              <strong>Type:</strong> 
              <span class="violation-badge" :class="getViolationClass(selectedViolation.violation_type)">
                {{ selectedViolation.violation_type }}
              </span>
            </div>
            <div class="info-item">
              <strong>Confidence:</strong> {{ (selectedViolation.confidence * 100).toFixed(1) }}%
            </div>
            <div class="info-item">
              <strong>Detected:</strong> {{ formatTimestamp(selectedViolation.timestamp) }}
            </div>
          </div>
          
          <div class="image-container">
            <div v-if="isImageLoading" class="image-loading">
              Loading annotated image...
            </div>
            <div v-else-if="previewImageSrc" class="image-wrapper">
              <img :src="previewImageSrc" alt="Violation Image" class="preview-image" />
              <div
                v-for="(box, index) in boundingBoxes"
                :key="index"
                class="bounding-box"
                :style="{
                  left: box.x1 + 'px',
                  top: box.y1 + 'px',
                  width: (box.x2 - box.x1) + 'px',
                  height: (box.y2 - box.y1) + 'px'
                }"
              >
                <span class="box-label">{{ box.label }}</span>
              </div>
            </div>
            <div v-else class="image-error">
              Failed to load annotated image
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import axios from 'axios'
import { ref, onMounted, computed } from 'vue'

const API_BASE = 'http://localhost:8000'

export default {
  name: 'TrafficViolationDashboard',
  setup() {
    const selectedFile = ref(null)
    const uploadMessage = ref('')
    const messageType = ref('info')
    const violations = ref([])
    const selectedViolation = ref(null)
    const previewImageSrc = ref('')
    const boundingBoxes = ref([])
    const isLoading = ref(true)
    const isUploading = ref(false)
    const isImageLoading = ref(false)
    const isDragOver = ref(false)
    const isOnline = ref(false)

    // Computed properties
    const helmetViolations = computed(() => 
      violations.value.filter(v => v.violation_type === 'Helmet Missing').length
    )
    
    const tripleRidingViolations = computed(() => 
      violations.value.filter(v => v.violation_type === 'Triple Riding').length
    )

    // Check backend status
    const checkBackendStatus = async () => {
      try {
        await axios.get(`${API_BASE}/health`)
        isOnline.value = true
      } catch (error) {
        isOnline.value = false
        console.error('Backend health check failed:', error)
      }
    }

    // Fetch violations on mount
    const fetchViolations = async () => {
      try {
        isLoading.value = true
        const response = await axios.get(`${API_BASE}/violations`)
        violations.value = response.data
        isOnline.value = true
      } catch (error) {
        console.error('Error fetching violations:', error)
        isOnline.value = false
        showMessage('Failed to load violations. Please check if the backend is running.', 'error')
      } finally {
        isLoading.value = false
      }
    }

    onMounted(async () => {
      await checkBackendStatus()
      await fetchViolations()
    })

    // Utility functions
    const showMessage = (message, type = 'info') => {
      uploadMessage.value = message
      messageType.value = type
      setTimeout(() => {
        uploadMessage.value = ''
      }, 5000)
    }

    const formatFileSize = (bytes) => {
      if (bytes === 0) return '0 Bytes'
      const k = 1024
      const sizes = ['Bytes', 'KB', 'MB']
      const i = Math.floor(Math.log(bytes) / Math.log(k))
      return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i]
    }

    const formatTimestamp = (timestamp) => {
      return new Date(timestamp).toLocaleString()
    }

    const getViolationClass = (type) => {
      switch (type) {
        case 'Helmet Missing':
          return 'violation-helmet'
        case 'Triple Riding':
          return 'violation-triple'
        default:
          return 'violation-none'
      }
    }

    // File handling
    const handleFileUpload = (event) => {
      const file = event.target.files[0]
      if (file && file.type.startsWith('image/')) {
        selectedFile.value = file
        showMessage('', 'info')
      } else {
        showMessage('Please select a valid image file', 'error')
      }
    }

    const handleDrop = (event) => {
      event.preventDefault()
      isDragOver.value = false
      const file = event.dataTransfer.files[0]
      if (file && file.type.startsWith('image/')) {
        selectedFile.value = file
        showMessage('', 'info')
      } else {
        showMessage('Please drop a valid image file', 'error')
      }
    }

    const clearSelection = () => {
      selectedFile.value = null
      uploadMessage.value = ''
    }

    // Upload image to backend
    const uploadImage = async () => {
      if (!selectedFile.value) return
      
      isUploading.value = true
      const formData = new FormData()
      formData.append('file', selectedFile.value)
      
      try {
        const response = await axios.post(`${API_BASE}/upload`, formData, {
          headers: {
            'Content-Type': 'multipart/form-data'
          }
        })
        
        showMessage('Image uploaded and analyzed successfully!', 'success')
        violations.value.unshift(response.data) // Add to beginning of array
        selectedFile.value = null
        
      } catch (error) {
        console.error('Error uploading image:', error)
        const errorMsg = error.response?.data?.detail || 'Error uploading image'
        showMessage(errorMsg, 'error')
      } finally {
        isUploading.value = false
      }
    }

    // Show image with bounding boxes
    const showImage = async (violation) => {
      selectedViolation.value = violation
      isImageLoading.value = true
      previewImageSrc.value = ''
      boundingBoxes.value = []
      
      try {
        const response = await axios.get(`${API_BASE}/image/${violation.id}`)
        previewImageSrc.value = response.data.image_url
        boundingBoxes.value = response.data.boxes
      } catch (error) {
        console.error('Error loading image:', error)
        showMessage('Error loading annotated image', 'error')
      } finally {
        isImageLoading.value = false
      }
    }

    const closeModal = () => {
      selectedViolation.value = null
      previewImageSrc.value = ''
      boundingBoxes.value = []
    }

    const deleteViolation = async (violationId) => {
      if (!confirm('Are you sure you want to delete this violation?')) return
      
      try {
        await axios.delete(`${API_BASE}/violations/${violationId}`)
        violations.value = violations.value.filter(v => v.id !== violationId)
        showMessage('Violation deleted successfully', 'success')
      } catch (error) {
        console.error('Error deleting violation:', error)
        showMessage('Error deleting violation', 'error')
      }
    }

    const handleImageError = (event) => {
      event.target.src = 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNDAiIGhlaWdodD0iNDAiIHZpZXdCb3g9IjAgMCA0MCA0MCIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHJlY3Qgd2lkdGg9IjQwIiBoZWlnaHQ9IjQwIiBmaWxsPSIjRjNGNEY2Ii8+CjxwYXRoIGQ9Ik0yMCAxNEMxNy43OTA5IDE0IDE2IDE1Ljc5MDkgMTYgMThDMTYgMjAuMjA5MSAxNy43OTA5IDIyIDIwIDIyQzIyLjIwOTEgMjIgMjQgMjAuMjA5MSAyNCAMMThDMjQgMTUuNzkwOSAyMi4yMDkxIDE0IDIwIDE0WiIgZmlsbD0iIzlDQTNBRiIvPgo8cGF0aCBkPSJNMTIgMjZMMTYgMjJMMjAgMjZMMjQgMjJMMjggMjZWMzBIMTJWMjZaIiBmaWxsPSIjOUNBM0FGIi8+Cjwvc3ZnPgo='
    }

    return {
      selectedFile,
      uploadMessage,
      messageType,
      violations,
      selectedViolation,
      previewImageSrc,
      boundingBoxes,
      isLoading,
      isUploading,
      isImageLoading,
      isDragOver,
      isOnline,
      helmetViolations,
      tripleRidingViolations,
      handleFileUpload,
      handleDrop,
      clearSelection,
      uploadImage,
      showImage,
      closeModal,
      deleteViolation,
      formatFileSize,
      formatTimestamp,
      getViolationClass,
      handleImageError
    }
  }
}
</script>

<style scoped>
* {
  box-sizing: border-box;
}

.app {
  max-width: 1200px;
  margin: 0 auto;
  padding: 20px;
  font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  min-height: 100vh;
}

.header {
  text-align: center;
  margin-bottom: 30px;
  color: white;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
}

.header h1 {
  margin: 0;
  font-size: 2.5rem;
  font-weight: bold;
  text-shadow: 0 2px 4px rgba(0,0,0,0.3);
}

.status {
  padding: 8px 16px;
  border-radius: 20px;
  font-weight: bold;
  font-size: 0.9rem;
}

.status.online {
  background: #10b981;
  color: white;
}

.status.offline {
  background: #ef4444;
  color: white;
}

.upload-section, .violations-section {
  background: white;
  border-radius: 15px;
  padding: 25px;
  margin-bottom: 30px;
  box-shadow: 0 10px 30px rgba(0,0,0,0.1);
}

.upload-section h2, .violations-section h2 {
  margin: 0 0 20px 0;
  color: #374151;
  font-size: 1.5rem;
}

.upload-area {
  border: 3px dashed #d1d5db;
  border-radius: 15px;
  padding: 40px;
  text-align: center;
  transition: all 0.3s ease;
  background: #fafafa;
}

.upload-area.drag-over {
  border-color: #3b82f6;
  background: #eff6ff;
}

.upload-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 15px;
}

.upload-icon {
  font-size: 3rem;
  opacity: 0.6;
}

.link-button {
  background: none;
  border: none;
  color: #3b82f6;
  text-decoration: underline;
  cursor: pointer;
  font-size: inherit;
}

.upload-hint {
  color: #6b7280;
  font-size: 0.9rem;
  margin: 0;
}

.file-selected {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 15px;
}

.file-info {
  text-align: center;
}

.file-name {
  font-weight: bold;
  color: #374151;
}

.file-size {
  color: #6b7280;
  margin-left: 10px;
}

.upload-actions {
  display: flex;
  gap: 10px;
}

.upload-btn, .clear-btn {
  background: #ef4444;
  color: white;
}

.clear-btn:hover {
  background: #dc2626;
}

.message {
  margin-top: 15px;
  padding: 12px;
  border-radius: 8px;
  font-weight: 500;
}

.message.success {
  background: #d1fae5;
  color: #065f46;
  border: 1px solid #a7f3d0;
}

.message.error {
  background: #fee2e2;
  color: #991b1b;
  border: 1px solid #fecaca;
}

.message.info {
  background: #dbeafe;
  color: #1e40af;
  border: 1px solid #93c5fd;
}

.stats-section {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 20px;
  margin-bottom: 30px;
}

.stat-card {
  background: white;
  padding: 25px;
  border-radius: 15px;
  text-align: center;
  box-shadow: 0 10px 30px rgba(0,0,0,0.1);
  transition: transform 0.2s ease;
}

.stat-card:hover {
  transform: translateY(-2px);
}

.stat-number {
  font-size: 2.5rem;
  font-weight: bold;
  color: #3b82f6;
  margin-bottom: 5px;
}

.stat-label {
  color: #6b7280;
  font-weight: 500;
}

.loading, .no-data {
  text-align: center;
  padding: 40px;
  color: #6b7280;
  font-size: 1.1rem;
}

.table-container {
  overflow-x: auto;
}

.violations-table {
  width: 100%;
  border-collapse: collapse;
  margin-top: 15px;
}

.violations-table th {
  background: #f8fafc;
  padding: 15px;
  text-align: left;
  font-weight: bold;
  color: #374151;
  border-bottom: 2px solid #e5e7eb;
}

.violations-table td {
  padding: 15px;
  border-bottom: 1px solid #e5e7eb;
}

.violation-row:hover {
  background: #f8fafc;
}

.thumbnail-container {
  width: 60px;
  height: 45px;
  overflow: hidden;
  border-radius: 6px;
  border: 1px solid #e5e7eb;
}

.thumbnail {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.violation-badge {
  padding: 4px 12px;
  border-radius: 20px;
  font-size: 0.85rem;
  font-weight: bold;
  white-space: nowrap;
}

.violation-helmet {
  background: #fee2e2;
  color: #991b1b;
}

.violation-triple {
  background: #fef3c7;
  color: #92400e;
}

.violation-none {
  background: #d1fae5;
  color: #065f46;
}

.action-buttons {
  display: flex;
  gap: 8px;
}

.view-btn, .delete-btn {
  background: none;
  border: 1px solid #d1d5db;
  padding: 6px 10px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s ease;
  font-size: 0.9rem;
}

.view-btn:hover {
  background: #3b82f6;
  color: white;
  border-color: #3b82f6;
}

.delete-btn:hover {
  background: #ef4444;
  color: white;
  border-color: #ef4444;
}

.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.7);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 1000;
  padding: 20px;
}

.modal-content {
  background: white;
  border-radius: 15px;
  max-width: 900px;
  width: 100%;
  max-height: 90vh;
  overflow-y: auto;
  box-shadow: 0 25px 50px rgba(0, 0, 0, 0.3);
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px 25px;
  border-bottom: 1px solid #e5e7eb;
}

.modal-header h3 {
  margin: 0;
  color: #374151;
  font-size: 1.3rem;
}

.close-btn {
  background: none;
  border: none;
  font-size: 1.5rem;
  cursor: pointer;
  color: #6b7280;
  padding: 5px;
  border-radius: 50%;
  width: 35px;
  height: 35px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.close-btn:hover {
  background: #f3f4f6;
  color: #374151;
}

.modal-body {
  padding: 25px;
}

.violation-info {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 15px;
  margin-bottom: 25px;
  padding: 20px;
  background: #f8fafc;
  border-radius: 10px;
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.info-item strong {
  color: #374151;
  font-size: 0.9rem;
}

.image-container {
  position: relative;
  background: #f8fafc;
  border-radius: 10px;
  padding: 20px;
  min-height: 400px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.image-loading, .image-error {
  color: #6b7280;
  font-size: 1.1rem;
  text-align: center;
}

.image-wrapper {
  position: relative;
  max-width: 100%;
  display: inline-block;
}

.preview-image {
  max-width: 100%;
  max-height: 600px;
  border-radius: 8px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

.bounding-box {
  position: absolute;
  border: 3px solid #ef4444;
  box-sizing: border-box;
  pointer-events: none;
}

.box-label {
  position: absolute;
  top: -25px;
  left: 0;
  background: #ef4444;
  color: white;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: bold;
  white-space: nowrap;
}

@media (max-width: 768px) {
  .app {
    padding: 10px;
  }
  
  .header {
    flex-direction: column;
    gap: 15px;
    text-align: center;
  }
  
  .header h1 {
    font-size: 2rem;
  }
  
  .upload-section, .violations-section {
    padding: 20px;
  }
  
  .upload-area {
    padding: 30px 20px;
  }
  
  .stats-section {
    grid-template-columns: 1fr;
  }
  
  .violations-table {
    font-size: 0.9rem;
  }
  
  .violations-table th,
  .violations-table td {
    padding: 10px 8px;
  }
  
  .modal-content {
    margin: 10px;
    max-height: 95vh;
  }
  
  .violation-info {
    grid-template-columns: 1fr;
    gap: 10px;
  }
}

.upload-btn {
  background: #3b82f6;
  color: white;
}

.upload-btn:hover:not(:disabled) {
  background: #2563eb;
}

.upload-btn:disabled {
  background: #9ca3af;
  cursor: not-allowed;
}

.clear-btn {
  background: #ef4444;
  color: white;
}

.clear-btn:hover {
  background: #dc2626;
}

.message {
  margin-top: 15px;
  padding: 12px;
  border-radius: 8px;
  font-weight: 500;
}

.message.success {
  background: #d1fae5;
  color: #065f46;
  border: 1px solid #a7f3d0;
}

.message.error {
  background: #fee2e2;
  color: #991b1b;
  border: 1px solid #fecaca;
}

.message.info {
  background: #dbeafe;
  color: #1e40af;
  border: 1px solid #93c5fd;
}


</style>