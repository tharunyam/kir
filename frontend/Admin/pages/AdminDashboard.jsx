import React, { useState, useEffect } from 'react';
import AdminSidebar from '../components/AdminSidebar';
import UserDropdown from '../components/UserDropdown';
import DashboardOverview from '../components/DashboardOverview';
import OrderManagement from '../components/OrderManagement';
import BusinessManagement from '../components/BusinessManagement';
import BusinessReview from '../components/BusinessReview';
import DeliveryPartnerReview from '../components/DeliveryPartnerReview';
import DeliveryFleet from '../components/DeliveryFleet';
import DeliveryPartnerDetails from '../components/DeliveryPartnerDetails';
import Analytics from '../components/Analytics';
import Analytics_Enhanced from '../components/Analytics_Enhanced';
import NotificationManagement from '../components/NotificationManagement';
import SnapshotManager from '../components/SnapshotManager';
import PlatformBlueprint from '../components/PlatformBlueprint';
import '../../css/admin/AdminDashboard.css';

const AdminDashboard = () => {
  const [activeSection, setActiveSection] = useState('dashboard');
  const [selectedProviderId, setSelectedProviderId] = useState(null);
  const [selectedProviderData, setSelectedProviderData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Admin dashboard is now accessible without token authentication
    setLoading(false);
  }, []);

  useEffect(() => {
    console.log('AdminDashboard activeSection changed to:', activeSection);
  }, [activeSection]);

  const renderContent = () => {
    console.log('AdminDashboard renderContent - activeSection:', activeSection);
    switch (activeSection) {
      case 'dashboard':
        return <DashboardOverview />;
      case 'orders':
        return <OrderManagement />;
      case 'businesses':
        console.log('Rendering BusinessManagement component');
        return <BusinessManagement />;
      case 'business-review':
        console.log('Rendering BusinessReview component');
        return <BusinessReview />;
      case 'delivery-partner-review':
        console.log('Rendering DeliveryPartnerReview component');
        return <DeliveryPartnerReview />;
      case 'delivery':
        return <DeliveryFleet onViewDetails={(providerId, providerData) => {
          setSelectedProviderId(providerId);
          setSelectedProviderData(providerData);
          setActiveSection('delivery-details');
        }} />;
      case 'delivery-details':
        return <DeliveryPartnerDetails 
          providerId={selectedProviderId}
          providerData={selectedProviderData}
          onBack={() => {
            setSelectedProviderId(null);
            setSelectedProviderData(null);
            setActiveSection('delivery');
          }}
        />;
      case 'notifications':
        return <NotificationManagement />;
      case 'analytics':
        return <Analytics_Enhanced />;
      case 'snapshot-manager':
        return <SnapshotManager />;
      // Platform Blueprint cases
      case 'platform-blueprint':
      case 'product-vision':
      case 'user-journey':
      case 'order-lifecycle':
      case 'system-architecture':
      case 'database-design':
      case 'api-specifications':
      case 'operational-workflows':
      case 'frontend-architecture':
        return <PlatformBlueprint activeSection={activeSection} />;
      default:
        return <DashboardOverview />;
    }
  };

  if (loading) {
    return (
      <div className="admin-loading">
        <div className="loading-spinner"></div>
        <h2>Loading Kirazee Admin Dashboard...</h2>
        <p className="loading-subtitle">Preparing your admin interface</p>
      </div>
    );
  }

  return (
    <div className="admin-dashboard">
      <AdminSidebar 
        activeSection={activeSection} 
        setActiveSection={setActiveSection} 
      />
      <div className="admin-main-content">
        <div className="admin-header">
          <UserDropdown />
        </div>
        <div className="admin-content">
          {renderContent()}
        </div>
      </div>
    </div>
  );
};

export default AdminDashboard;
