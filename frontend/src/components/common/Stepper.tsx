import React from 'react';
import { Check, Lock } from 'lucide-react';
import { useShipment } from '../../context/ShipmentContext';

interface StepItem {
  id: number;
  label: string;
  statusLabel?: (current: number, unlocked: boolean) => string;
}

export const Stepper: React.FC = () => {
  const { currentStep, setStep, canAccessStep, hasExtractedDocument } = useShipment();

  const steps: StepItem[] = [
    {
      id: 1,
      label: 'Upload & details',
      statusLabel: (curr) => (curr > 1 ? 'Completed' : 'Active')
    },
    {
      id: 2,
      label: 'AI validation',
      statusLabel: (curr, unlocked) => (!unlocked ? 'Locked' : curr > 2 ? 'Completed' : curr === 2 ? 'In progress' : 'Ready')
    },
    {
      id: 3,
      label: 'Review & fix',
      statusLabel: (curr, unlocked) => (!unlocked ? 'Locked' : curr > 3 ? 'Completed' : curr === 3 ? 'In progress' : 'Ready')
    },
    {
      id: 4,
      label: 'Report & submit',
      statusLabel: (curr, unlocked) => (!unlocked ? 'Locked' : curr === 4 ? 'In progress' : 'Ready')
    }
  ];

  return (
    <div className="w-full bg-white border-b border-cb-border-light shadow-sm py-4 px-4 sm:px-8">
      <div className="max-w-4xl mx-auto">
        <nav aria-label="Progress">
          <ol className="flex items-center justify-between relative">
            {steps.map((step, idx) => {
              const unlocked = canAccessStep(step.id);
              const isCompleted = hasExtractedDocument && currentStep > step.id;
              const isCurrent = currentStep === step.id;

              return (
                <li key={step.id} className="relative flex-1 flex flex-col items-center group">
                  {/* Connecting Line between steps */}
                  {idx !== 0 && (
                    <div
                      className={`absolute top-4 -left-1/2 w-full h-[2px] -translate-y-1/2 transition-colors duration-300 ${
                        currentStep >= step.id && hasExtractedDocument ? 'bg-gray-800' : 'bg-gray-200'
                      }`}
                      style={{ zIndex: 0 }}
                    />
                  )}

                  {/* Step Bubble / Button */}
                  <button
                    type="button"
                    disabled={!unlocked}
                    title={!unlocked ? (!hasExtractedDocument ? 'Upload and extract a document in Step 1 first' : 'Complete the previous pipeline step first') : step.label}
                    onClick={() => {
                      if (unlocked) {
                        setStep(step.id);
                      }
                    }}
                    className={`relative z-10 w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold transition-all duration-200 ${
                      isCompleted
                        ? 'bg-gray-900 text-white shadow-sm ring-2 ring-gray-900 ring-offset-2'
                        : isCurrent
                        ? 'bg-cb-gold text-gray-950 ring-2 ring-cb-gold ring-offset-2 font-extrabold shadow'
                        : unlocked
                        ? 'bg-white border-2 border-cb-gold text-cb-brown hover:bg-amber-50 cursor-pointer'
                        : 'bg-gray-100 border-2 border-gray-200 text-gray-400 cursor-not-allowed'
                    }`}
                  >
                    {isCompleted ? (
                      <Check className="w-4 h-4 stroke-[3]" />
                    ) : !unlocked ? (
                      <Lock className="w-3.5 h-3.5" />
                    ) : (
                      <span>{step.id}</span>
                    )}
                  </button>

                  {/* Step Label & Subtext */}
                  <div className="text-center mt-2">
                    <span
                      className={`block text-xs md:text-sm font-semibold transition-colors ${
                        isCurrent
                          ? 'text-gray-900'
                          : isCompleted
                          ? 'text-gray-800'
                          : unlocked
                          ? 'text-gray-600'
                          : 'text-gray-400'
                      }`}
                    >
                      {step.label}
                    </span>
                    <span className="text-[11px] text-gray-400 hidden sm:block">
                      {step.statusLabel ? step.statusLabel(currentStep, unlocked) : ''}
                    </span>
                  </div>
                </li>
              );
            })}
          </ol>
        </nav>
      </div>
    </div>
  );
};
