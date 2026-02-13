import axios from 'axios';

// Configure axios base URL - same as adminService
const api = axios.create({
  baseURL: 'https://dev-kirazee.zdotapps.in/kirazee/api/v1/admin',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  }
});

// Add auth token if available
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('authToken');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

class DashboardSnapshotService {
  constructor() {
    this.baseURL = '/snapshot';
  }

  /**
   * Manually trigger snapshot calculation
   * @returns {Promise} Snapshot calculation result
   */
  async calculateSnapshot() {
    try {
      const response = await api.post(`${this.baseURL}/calculate/`);
      return {
        success: true,
        data: response.data.data,
        message: response.data.message
      };
    } catch (error) {
      const errorMessage = error.response?.data?.message || 'Failed to calculate snapshot';
      return {
        success: false,
        message: errorMessage,
        error: error.response?.data
      };
    }
  }

  /**
   * Get snapshot status and history
   * @returns {Promise} Snapshot status and recent history
   */
  async getSnapshotStatus() {
    try {
      const response = await api.get(`${this.baseURL}/calculate/`);
      return {
        success: true,
        data: response.data.data,
        message: response.data.message
      };
    } catch (error) {
      const errorMessage = error.response?.data?.message || 'Failed to get snapshot status';
      return {
        success: false,
        message: errorMessage,
        error: error.response?.data
      };
    }
  }

  /**
   * Get schedule information and cron job status
   * @returns {Promise} Schedule health and setup instructions
   */
  async getScheduleInfo() {
    try {
      const response = await api.get(`${this.baseURL}/schedule/`);
      return {
        success: true,
        data: response.data.data,
        message: response.data.message
      };
    } catch (error) {
      const errorMessage = error.response?.data?.message || 'Failed to get schedule info';
      return {
        success: false,
        message: errorMessage,
        error: error.response?.data
      };
    }
  }

  /**
   * Check if current user is admin
   * @returns {boolean} True if user is admin
   */
  isAdmin() {
    // TEMPORARY: Return true for testing
    return true;
    
    // Original admin check logic (commented out for testing)
    /*
    try {
      const user = JSON.parse(localStorage.getItem('user') || '{}');
      return user.is_staff || user.is_admin || user.role === 'admin' || user.role === 'superadmin' || user.is_superuser;
    } catch (error) {
      return false;
    }
    */
  }

  /**
   * Check if current user is super admin
   * @returns {boolean} True if user is super admin
   */
  isSuperAdmin() {
    // Implement based on your auth system
    const user = JSON.parse(localStorage.getItem('user') || '{}');
    return user.is_superuser || user.role === 'superadmin';
  }

  /**
   * Format time ago
   * @param {number} minutes - Minutes ago
   * @returns {string} Formatted time
   */
  formatTimeAgo(minutes) {
    if (minutes < 60) return `${minutes} minutes ago`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return `${hours} hour${hours > 1 ? 's' : ''} ago`;
    const days = Math.floor(hours / 24);
    return `${days} day${days > 1 ? 's' : ''} ago`;
  }

  /**
   * Get status color
   * @param {string} status - Status string
   * @returns {string} CSS color class
   */
  getStatusColor(status) {
    const colors = {
      'healthy': 'success',
      'active': 'success',
      'stale': 'warning',
      'irregular': 'warning',
      'no_snapshots': 'danger',
      'error': 'danger'
    };
    return colors[status] || 'secondary';
  }
}

export const dashboardSnapshotService = new DashboardSnapshotService();
export default dashboardSnapshotService;
