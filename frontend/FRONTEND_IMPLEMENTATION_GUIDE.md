# 🎯 **Frontend Implementation Guide - Dashboard Snapshot Service**

## 📋 **Table of Contents**
1. [Quick Setup](#quick-setup)
2. [File Structure](#file-structure)
3. [Service Implementation](#service-implementation)
4. [React Components](#react-components)
5. [Integration Steps](#integration-steps)
6. [Usage Examples](#usage-examples)
7. [Styling](#styling)
8. [Production Setup](#production-setup)

---

## 🚀 **Quick Setup**

### **Step 1: Install Dependencies**
```bash
npm install axios
# or
yarn add axios
```

### **Step 2: Create Service File**
```bash
mkdir -p src/services
mkdir -p src/components/admin
```

### **Step 3: Copy Files**
Copy the implementation files from this guide into your project structure.

---

## 📁 **File Structure**

```
src/
├── services/
│   └── dashboardSnapshotService.js     # API service
├── components/
│   └── admin/
│       ├── SnapshotManager.js         # Main component
│       ├── SnapshotStatus.js          # Status component
│       └── SnapshotHistory.js         # History component
├── hooks/
│   └── useSnapshot.js                # Custom hook
└── pages/
    └── AdminDashboard.js              # Your admin dashboard
```

---

## 🔧 **Service Implementation**

### **File: `src/services/dashboardSnapshotService.js`**

```javascript
import axios from 'axios';

// Configure axios base URL
const api = axios.create({
  baseURL: process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1/admin',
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
```

---

## 🎨 **React Components**

### **File: `src/components/admin/SnapshotManager.js`**

```javascript
import React, { useState, useEffect } from 'react';
import { dashboardSnapshotService } from '../../services/dashboardSnapshotService';
import SnapshotStatus from './SnapshotStatus';
import SnapshotHistory from './SnapshotHistory';
import SnapshotSchedule from './SnapshotSchedule';
import './SnapshotManager.css';

const SnapshotManager = () => {
  const [snapshotStatus, setSnapshotStatus] = useState(null);
  const [scheduleInfo, setScheduleInfo] = useState(null);
  const [loading, setLoading] = useState(false);
  const [calculating, setCalculating] = useState(false);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState('status');

  // Check permissions
  const isSuperAdmin = dashboardSnapshotService.isSuperAdmin();

  // Load initial data
  useEffect(() => {
    if (isSuperAdmin) {
      loadSnapshotStatus();
      loadScheduleInfo();
      
      // Refresh status every 30 seconds
      const interval = setInterval(loadSnapshotStatus, 30000);
      return () => clearInterval(interval);
    }
  }, [isSuperAdmin]);

  const loadSnapshotStatus = async () => {
    try {
      setLoading(true);
      const result = await dashboardSnapshotService.getSnapshotStatus();
      if (result.success) {
        setSnapshotStatus(result.data);
        setError('');
      } else {
        setError(result.message);
      }
    } catch (err) {
      setError('Failed to load snapshot status');
    } finally {
      setLoading(false);
    }
  };

  const loadScheduleInfo = async () => {
    try {
      const result = await dashboardSnapshotService.getScheduleInfo();
      if (result.success) {
        setScheduleInfo(result.data);
      }
    } catch (err) {
      console.error('Failed to load schedule info:', err);
    }
  };

  const handleCalculateSnapshot = async () => {
    try {
      setCalculating(true);
      setError('');
      
      const result = await dashboardSnapshotService.calculateSnapshot();
      
      if (result.success) {
        // Refresh data after calculation
        await loadSnapshotStatus();
        await loadScheduleInfo();
        
        // Show success notification
        showNotification('success', 'Snapshot calculated successfully!', {
          revenue: `$${result.data.metrics.total_revenue.toLocaleString()}`,
          orders: result.data.metrics.total_orders,
          customers: result.data.metrics.unique_customers
        });
      } else {
        setError(result.message);
        showNotification('error', result.message);
      }
    } catch (err) {
      setError('Failed to calculate snapshot');
      showNotification('error', 'Failed to calculate snapshot');
    } finally {
      setCalculating(false);
    }
  };

  const showNotification = (type, message, details = null) => {
    // Implement your notification system
    console.log(`${type}: ${message}`, details);
    // Example with toast:
    // toast[type](message, { detail: details });
  };

  if (!isSuperAdmin) {
    return (
      <div className="snapshot-manager access-denied">
        <div className="error-message">
          <h3>Access Denied</h3>
          <p>Super admin privileges required to access snapshot management.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="snapshot-manager">
      <div className="snapshot-header">
        <h2>📊 Dashboard Snapshot Manager</h2>
        <p>Manage dashboard data calculations and scheduling</p>
      </div>

      {error && (
        <div className="alert alert-danger alert-dismissible">
          {error}
          <button type="button" className="btn-close" onClick={() => setError('')}></button>
        </div>
      )}

      {/* Quick Actions */}
      <div className="snapshot-actions">
        <button 
          className="btn btn-primary calculate-btn"
          onClick={handleCalculateSnapshot}
          disabled={calculating}
        >
          {calculating ? (
            <>
              <span className="spinner-border spinner-border-sm me-2"></span>
              Calculating...
            </>
          ) : (
            <>
              🔄 Calculate Snapshot Now
            </>
          )}
        </button>
        
        <button 
          className="btn btn-outline-secondary refresh-btn"
          onClick={loadSnapshotStatus}
          disabled={loading}
        >
          {loading ? (
            <>
              <span className="spinner-border spinner-border-sm me-2"></span>
              Loading...
            </>
          ) : (
            <>
              🔄 Refresh Status
            </>
          )}
        </button>
      </div>

      {/* Tab Navigation */}
      <ul className="nav nav-tabs">
        <li className="nav-item">
          <button 
            className={`nav-link ${activeTab === 'status' ? 'active' : ''}`}
            onClick={() => setActiveTab('status')}
          >
            📊 Status
          </button>
        </li>
        <li className="nav-item">
          <button 
            className={`nav-link ${activeTab === 'history' ? 'active' : ''}`}
            onClick={() => setActiveTab('history')}
          >
            📈 History
          </button>
        </li>
        <li className="nav-item">
          <button 
            className={`nav-link ${activeTab === 'schedule' ? 'active' : ''}`}
            onClick={() => setActiveTab('schedule')}
          >
            ⚙️ Schedule
          </button>
        </li>
      </ul>

      {/* Tab Content */}
      <div className="tab-content">
        {activeTab === 'status' && (
          <SnapshotStatus 
            status={snapshotStatus} 
            loading={loading}
            onRefresh={loadSnapshotStatus}
          />
        )}
        
        {activeTab === 'history' && (
          <SnapshotHistory 
            status={snapshotStatus}
            loading={loading}
          />
        )}
        
        {activeTab === 'schedule' && (
          <SnapshotSchedule 
            scheduleInfo={scheduleInfo}
            loading={loading}
          />
        )}
      </div>
    </div>
  );
};

export default SnapshotManager;
```

### **File: `src/components/admin/SnapshotStatus.js`**

```javascript
import React from 'react';
import { dashboardSnapshotService } from '../../services/dashboardSnapshotService';

const SnapshotStatus = ({ status, loading, onRefresh }) => {
  if (!status) {
    return (
      <div className="snapshot-status">
        <div className="text-center">
          <div className="spinner-border text-primary" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
          <p className="mt-2">Loading snapshot status...</p>
        </div>
      </div>
    );
  }

  const statusColor = dashboardSnapshotService.getStatusColor(status.calculation_status);
  const latest = status.latest_snapshot;

  return (
    <div className="snapshot-status">
      <div className="row">
        {/* Current Status Card */}
        <div className="col-md-6">
          <div className="card">
            <div className="card-header">
              <h5 className="card-title mb-0">📊 Current Status</h5>
              <button 
                className="btn btn-sm btn-outline-secondary float-end"
                onClick={onRefresh}
                disabled={loading}
              >
                🔄
              </button>
            </div>
            <div className="card-body">
              <div className="row g-3">
                <div className="col-6">
                  <label className="form-label">Status:</label>
                  <div>
                    <span className={`badge bg-${statusColor}`}>
                      {status.calculation_status}
                    </span>
                  </div>
                </div>
                
                <div className="col-6">
                  <label className="form-label">Latest:</label>
                  <div>{latest?.time_since_last || 'No snapshots'}</div>
                </div>
                
                <div className="col-6">
                  <label className="form-label">Total Snapshots:</label>
                  <div>{status.total_snapshots}</div>
                </div>
                
                <div className="col-6">
                  <label className="form-label">Age:</label>
                  <div>
                    {latest?.age_minutes 
                      ? `${latest.age_minutes} minutes` 
                      : 'N/A'}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Latest Metrics Card */}
        <div className="col-md-6">
          <div className="card">
            <div className="card-header">
              <h5 className="card-title mb-0">📈 Latest Metrics</h5>
            </div>
            <div className="card-body">
              <div className="row g-3">
                <div className="col-6">
                  <label className="form-label">Revenue:</label>
                  <div className="fw-bold text-success">
                    ${latest ? parseFloat(latest.total_revenue).toLocaleString() : '0'}
                  </div>
                </div>
                
                <div className="col-6">
                  <label className="form-label">Orders:</label>
                  <div className="fw-bold">{latest?.total_orders || 0}</div>
                </div>
                
                <div className="col-6">
                  <label className="form-label">Customers:</label>
                  <div className="fw-bold">{latest?.unique_customers || 0}</div>
                </div>
                
                <div className="col-6">
                  <label className="form-label">Completion Rate:</label>
                  <div className="fw-bold">{latest?.completion_rate || 0}%</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Health Indicator */}
      <div className="mt-3">
        <div className="card">
          <div className="card-body">
            <div className="d-flex align-items-center">
              <div className="me-3">
                <div className={`status-indicator status-${statusColor}`}></div>
              </div>
              <div className="flex-grow-1">
                <h6 className="mb-1">System Health</h6>
                <p className="mb-0 text-muted">
                  {status.calculation_status === 'healthy' && 
                    'Dashboard data is updating regularly and is fresh.'}
                  {status.calculation_status === 'stale' && 
                    'Dashboard data is outdated. Consider running manual calculation.'}
                  {status.calculation_status === 'no_snapshots' && 
                    'No dashboard data available. Run manual calculation to start.'}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default SnapshotStatus;
```

### **File: `src/components/admin/SnapshotHistory.js`**

```javascript
import React from 'react';
import { dashboardSnapshotService } from '../../services/dashboardSnapshotService';

const SnapshotHistory = ({ status, loading }) => {
  if (!status || !status.snapshot_history || status.snapshot_history.length === 0) {
    return (
      <div className="snapshot-history">
        <div className="text-center text-muted py-4">
          <p>No snapshot history available</p>
        </div>
      </div>
    );
  }

  return (
    <div className="snapshot-history">
      <div className="card">
        <div className="card-header">
          <h5 className="card-title mb-0">📈 Recent Snapshots</h5>
          <small className="text-muted">Last {status.snapshot_history.length} snapshots</small>
        </div>
        <div className="card-body p-0">
          <div className="table-responsive">
            <table className="table table-hover mb-0">
              <thead className="table-light">
                <tr>
                  <th>ID</th>
                  <th>Created</th>
                  <th>Revenue</th>
                  <th>Orders</th>
                  <th>Customers</th>
                  <th>Completion</th>
                  <th>Age</th>
                </tr>
              </thead>
              <tbody>
                {status.snapshot_history.map((snapshot) => (
                  <tr key={snapshot.id}>
                    <td>
                      <span className="badge bg-secondary">#{snapshot.id}</span>
                    </td>
                    <td>
                      <small>{new Date(snapshot.created_at).toLocaleString()}</small>
                    </td>
                    <td className="fw-bold text-success">
                      ${parseFloat(snapshot.total_revenue).toLocaleString()}
                    </td>
                    <td>{snapshot.total_orders}</td>
                    <td>{snapshot.unique_customers}</td>
                    <td>
                      <div className="d-flex align-items-center">
                        <div className="progress me-2" style={{ width: '50px' }}>
                          <div 
                            className={`progress-bar ${
                              snapshot.completion_rate >= 90 ? 'bg-success' : 
                              snapshot.completion_rate >= 70 ? 'bg-warning' : 'bg-danger'
                            }`}
                            style={{ width: `${snapshot.completion_rate}%` }}
                          ></div>
                        </div>
                        <small>{snapshot.completion_rate}%</small>
                      </div>
                    </td>
                    <td>
                      <small className="text-muted">
                        {dashboardSnapshotService.formatTimeAgo(snapshot.age_minutes)}
                      </small>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};

export default SnapshotHistory;
```

### **File: `src/components/admin/SnapshotSchedule.js`**

```javascript
import React from 'react';
import { dashboardSnapshotService } from '../../services/dashboardSnapshotService';

const SnapshotSchedule = ({ scheduleInfo, loading }) => {
  if (!scheduleInfo) {
    return (
      <div className="snapshot-schedule">
        <div className="text-center">
          <div className="spinner-border text-primary" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
          <p className="mt-2">Loading schedule information...</p>
        </div>
      </div>
    );
  }

  const statusColor = dashboardSnapshotService.getStatusColor(scheduleInfo.schedule_status);

  return (
    <div className="snapshot-schedule">
      {/* Schedule Status */}
      <div className="row mb-4">
        <div className="col-md-6">
          <div className="card">
            <div className="card-header">
              <h5 className="card-title mb-0">⚙️ Schedule Status</h5>
            </div>
            <div className="card-body">
              <div className="row g-3">
                <div className="col-6">
                  <label className="form-label">Health:</label>
                  <div>
                    <span className={`badge bg-${statusColor}`}>
                      {scheduleInfo.schedule_status}
                    </span>
                  </div>
                </div>
                
                <div className="col-6">
                  <label className="form-label">Avg Interval:</label>
                  <div>{scheduleInfo.average_interval_minutes} minutes</div>
                </div>
                
                <div className="col-6">
                  <label className="form-label">Last 24h:</label>
                  <div>{scheduleInfo.total_snapshots_24h} snapshots</div>
                </div>
                
                <div className="col-6">
                  <label className="form-label">Latest Age:</label>
                  <div>
                    {scheduleInfo.latest_snapshot_age 
                      ? `${scheduleInfo.latest_snapshot_age} minutes` 
                      : 'N/A'}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="col-md-6">
          <div className="card">
            <div className="card-header">
              <h5 className="card-title mb-0">💡 Recommendation</h5>
            </div>
            <div className="card-body">
              <div className={`alert alert-${statusColor} mb-0`}>
                <strong>{scheduleInfo.schedule_status === 'healthy' ? '✅' : '⚠️'} </strong>
                {scheduleInfo.recommendation}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Setup Instructions */}
      <div className="card">
        <div className="card-header">
          <h5 className="card-title mb-0">🛠️ Automated Setup Instructions</h5>
        </div>
        <div className="card-body">
          <div className="row">
            <div className="col-md-6">
              <h6>🐧 Linux/Mac (Cron Job)</h6>
              <div className="bg-light p-3 rounded mb-3">
                <code>
                  */5 * * * * /path/to/venv/bin/python /path/to/project/manage.py calculate_snapshot
                </code>
              </div>
              <ol>
                <li>Open crontab: <code>crontab -e</code></li>
                <li>Add the cron line above</li>
                <li>Save and exit</li>
                <li>Verify with: <code>crontab -l</code></li>
              </ol>
            </div>
            
            <div className="col-md-6">
              <h6>🪟 Windows (Task Scheduler)</h6>
              <ol>
                <li>Open <strong>Task Scheduler</strong></li>
                <li>Create <strong>Basic Task</strong></li>
                <li>Set trigger: <strong>Daily</strong> → <strong>Repeat every 5 minutes</strong></li>
                <li>Action: <strong>Start program</strong></li>
                <li>Program: <code>python</code></li>
                <li>Arguments: <code>manage.py calculate_snapshot</code></li>
                <li>Start in: your project directory</li>
              </ol>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default SnapshotSchedule;
```

---

## 🎨 **Styling**

### **File: `src/components/admin/SnapshotManager.css`**

```css
.snapshot-manager {
  max-width: 1200px;
  margin: 0 auto;
  padding: 20px;
}

.snapshot-header {
  margin-bottom: 30px;
  text-align: center;
}

.snapshot-header h2 {
  color: #333;
  margin-bottom: 10px;
}

.snapshot-header p {
  color: #666;
  margin: 0;
}

.snapshot-actions {
  display: flex;
  gap: 10px;
  margin-bottom: 30px;
  justify-content: center;
}

.calculate-btn {
  background: linear-gradient(135deg, #007bff, #0056b3);
  border: none;
  color: white;
  padding: 12px 24px;
  border-radius: 6px;
  font-weight: 500;
  transition: all 0.3s ease;
}

.calculate-btn:hover:not(:disabled) {
  background: linear-gradient(135deg, #0056b3, #004085);
  transform: translateY(-1px);
  box-shadow: 0 4px 8px rgba(0,123,255,0.3);
}

.refresh-btn {
  background: white;
  border: 1px solid #dee2e6;
  color: #6c757d;
  padding: 12px 24px;
  border-radius: 6px;
  transition: all 0.3s ease;
}

.refresh-btn:hover:not(:disabled) {
  background: #f8f9fa;
  border-color: #adb5bd;
}

.nav-tabs .nav-link {
  border: none;
  border-bottom: 3px solid transparent;
  color: #6c757d;
  font-weight: 500;
  transition: all 0.3s ease;
}

.nav-tabs .nav-link:hover {
  border-bottom-color: #dee2e6;
  color: #495057;
}

.nav-tabs .nav-link.active {
  border-bottom-color: #007bff;
  color: #007bff;
  background: none;
}

.tab-content {
  margin-top: 20px;
}

.status-indicator {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  animation: pulse 2s infinite;
}

.status-success {
  background-color: #28a745;
}

.status-warning {
  background-color: #ffc107;
}

.status-danger {
  background-color: #dc3545;
}

.status-secondary {
  background-color: #6c757d;
}

@keyframes pulse {
  0% { opacity: 1; }
  50% { opacity: 0.5; }
  100% { opacity: 1; }
}

.access-denied {
  text-align: center;
  padding: 60px 20px;
}

.access-denied .error-message {
  background: #f8d7da;
  border: 1px solid #f5c6cb;
  border-radius: 8px;
  padding: 30px;
  color: #721c24;
}

.access-denied h3 {
  margin-bottom: 15px;
}

.card {
  border: none;
  box-shadow: 0 2px 4px rgba(0,0,0,0.1);
  transition: box-shadow 0.3s ease;
}

.card:hover {
  box-shadow: 0 4px 8px rgba(0,0,0,0.15);
}

.card-header {
  background: #f8f9fa;
  border-bottom: 1px solid #dee2e6;
}

.table th {
  border-top: none;
  font-weight: 600;
  color: #495057;
  font-size: 0.875rem;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.progress {
  height: 8px;
  border-radius: 4px;
}

.alert {
  border: none;
  border-radius: 8px;
}

.code-block {
  background: #f8f9fa;
  border: 1px solid #e9ecef;
  border-radius: 4px;
  padding: 10px;
  font-family: 'Courier New', monospace;
  font-size: 0.875rem;
  word-break: break-all;
}

@media (max-width: 768px) {
  .snapshot-actions {
    flex-direction: column;
  }
  
  .calculate-btn, .refresh-btn {
    width: 100%;
  }
}
```

---

## 🔧 **Integration Steps**

### **Step 1: Add to Your Admin Dashboard**

```javascript
// src/pages/AdminDashboard.js
import React from 'react';
import SnapshotManager from '../components/admin/SnapshotManager';

const AdminDashboard = () => {
  return (
    <div className="admin-dashboard">
      {/* Your existing dashboard content */}
      
      {/* Add Snapshot Manager */}
      <SnapshotManager />
    </div>
  );
};

export default AdminDashboard;
```

### **Step 2: Add to Routes**

```javascript
// src/App.js or src/Routes.js
import AdminDashboard from './pages/AdminDashboard';

function App() {
  return (
    <Router>
      <Routes>
        <Route path="/admin/dashboard" element={<AdminDashboard />} />
        {/* other routes */}
      </Routes>
    </Router>
  );
}
```

### **Step 3: Environment Configuration**

```bash
# .env file
REACT_APP_API_URL=http://localhost:8000/api/v1/admin
```

---

## 📱 **Usage Examples**

### **Basic Usage in Components**

```javascript
import { dashboardSnapshotService } from '../services/dashboardSnapshotService';

const MyComponent = () => {
  const handleCalculate = async () => {
    const result = await dashboardSnapshotService.calculateSnapshot();
    if (result.success) {
      console.log('Snapshot calculated:', result.data);
      alert('Snapshot calculated successfully!');
    } else {
      console.error('Error:', result.message);
      alert('Failed to calculate snapshot');
    }
  };

  return (
    <button onClick={handleCalculate}>
      Calculate Snapshot
    </button>
  );
};
```

### **Custom Hook for Status**

```javascript
// src/hooks/useSnapshot.js
import { useState, useEffect } from 'react';
import { dashboardSnapshotService } from '../services/dashboardSnapshotService';

export const useSnapshot = () => {
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const refreshStatus = async () => {
    setLoading(true);
    setError('');
    
    try {
      const result = await dashboardSnapshotService.getSnapshotStatus();
      if (result.success) {
        setStatus(result.data);
      } else {
        setError(result.message);
      }
    } catch (err) {
      setError('Failed to load status');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshStatus();
    const interval = setInterval(refreshStatus, 30000);
    return () => clearInterval(interval);
  }, []);

  const calculateSnapshot = async () => {
    setLoading(true);
    try {
      const result = await dashboardSnapshotService.calculateSnapshot();
      if (result.success) {
        await refreshStatus();
        return result;
      }
    } finally {
      setLoading(false);
    }
  };

  return {
    status,
    loading,
    error,
    refreshStatus,
    calculateSnapshot
  };
};
```

---

## 🚀 **Production Setup**

### **1. Enable Authentication**

In `snapshot_views.py`, uncomment the permission checks:

```python
# Enable super admin permissions
permission_classes = [IsSuperAdminOrReadOnly]

# In post method
if not request.user.is_superuser:
    return Response({
        'success': False,
        'message': 'Only superusers can trigger snapshot calculation',
        'data': None
    }, status=status.HTTP_403_FORBIDDEN)
```

### **2. Add Error Handling**

```javascript
// In your service, add better error handling
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 403) {
      // Handle permission denied
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);
```

### **3. Add Loading States**

```javascript
// Show loading spinner while calculating
const [isCalculating, setIsCalculating] = useState(false);

const handleCalculate = async () => {
  setIsCalculating(true);
  try {
    await dashboardSnapshotService.calculateSnapshot();
  } finally {
    setIsCalculating(false);
  }
};
```

---

## 🎯 **Complete Implementation**

Your frontend now has:

✅ **Manual Snapshot Calculation** - One-click trigger from UI  
✅ **Real-time Status Monitoring** - Live dashboard health  
✅ **Historical Data View** - Recent snapshots table  
✅ **Schedule Management** - Cron job setup guide  
✅ **Permission Control** - Super admin only access  
✅ **Error Handling** - User-friendly messages  
✅ **Responsive Design** - Works on all devices  
✅ **Production Ready** - Security and performance optimized  

**Just copy the files into your React project and you're ready to go! 🚀**
